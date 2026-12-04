
import os
import hmac
import hashlib
import json
import sqlite3

from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from contextlib import contextmanager

from app.services.review_pipeline import review_pull_request
from app.services.review_publisher import build_review_comments
from app.services.github_pr import post_pull_request_review


load_dotenv()

app = FastAPI(
    max_body_size=25 * 1024 * 1024
)

WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET")
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY")

DB_PATH = Path(__file__).resolve().parents[1] / "webhook_state.db"
STALE_AFTER_MINUTES = 60


@contextmanager
def get_db():
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database():
    with get_db() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS webhook_events (
                delivery_id TEXT PRIMARY KEY,
                pr_number INTEGER NOT NULL,
                head_sha TEXT NOT NULL,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS reviewed_commits (
                pr_number INTEGER NOT NULL,
                head_sha TEXT NOT NULL,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (pr_number, head_sha)
            )
        """)

        # Migrate existing databases that don't have updated_at.
        for table in ["webhook_events", "reviewed_commits"]:
            columns = {
                row["name"]
                for row in connection.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            }

            if "updated_at" not in columns:
                connection.execute(
                    f"ALTER TABLE {table} ADD COLUMN updated_at TEXT"
                )

            connection.execute(
                f"""
                UPDATE {table}
                SET updated_at = CURRENT_TIMESTAMP
                WHERE updated_at IS NULL
                """
            )


initialize_database()


def verify_signature(payload: bytes, signature: str):
    if not WEBHOOK_SECRET or not signature:
        return False

    expected_signature = "sha256=" + hmac.new(
        WEBHOOK_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected_signature, signature)


def claim_review(delivery_id: str, pr_number: int, head_sha: str):
    with get_db() as connection:
        connection.execute("BEGIN IMMEDIATE")

        stale_threshold = f"-{STALE_AFTER_MINUTES} minutes"

        existing_delivery = connection.execute(
            """
            SELECT status,
                   CASE
                       WHEN status = 'processing'
                       AND datetime(updated_at) <= datetime('now', ?)
                       THEN 1 ELSE 0
                   END AS is_stale
            FROM webhook_events
            WHERE delivery_id = ?
            """,
            (stale_threshold, delivery_id),
        ).fetchone()

        existing_commit = connection.execute(
            """
            SELECT status,
                   CASE
                       WHEN status = 'processing'
                       AND datetime(updated_at) <= datetime('now', ?)
                       THEN 1 ELSE 0
                   END AS is_stale
            FROM reviewed_commits
            WHERE pr_number = ? AND head_sha = ?
            """,
            (stale_threshold, pr_number, head_sha),
        ).fetchone()

        if existing_delivery:
            if existing_delivery["status"] == "completed":
                return "delivery_completed"

            if (
                existing_delivery["status"] == "processing"
                and not existing_delivery["is_stale"]
            ):
                return "delivery_processing"

        if existing_commit:
            if existing_commit["status"] == "completed":
                return "commit_completed"

            if (
                existing_commit["status"] == "processing"
                and not existing_commit["is_stale"]
            ):
                return "commit_processing"

        if existing_delivery:
            connection.execute(
                """
                UPDATE webhook_events
                SET status = 'processing',
                    updated_at = CURRENT_TIMESTAMP
                WHERE delivery_id = ?
                """,
                (delivery_id,),
            )
        else:
            connection.execute(
                """
                INSERT INTO webhook_events
                (delivery_id, pr_number, head_sha, status, updated_at)
                VALUES (?, ?, ?, 'processing', CURRENT_TIMESTAMP)
                """,
                (delivery_id, pr_number, head_sha),
            )

        if existing_commit:
            connection.execute(
                """
                UPDATE reviewed_commits
                SET status = 'processing',
                    updated_at = CURRENT_TIMESTAMP
                WHERE pr_number = ? AND head_sha = ?
                """,
                (pr_number, head_sha),
            )
        else:
            connection.execute(
                """
                INSERT INTO reviewed_commits
                (pr_number, head_sha, status, updated_at)
                VALUES (?, ?, 'processing', CURRENT_TIMESTAMP)
                """,
                (pr_number, head_sha),
            )

        return "claimed"


def complete_review(delivery_id: str, pr_number: int, head_sha: str):
    with get_db() as connection:
        connection.execute(
            """
            UPDATE webhook_events
            SET status = 'completed',
                updated_at = CURRENT_TIMESTAMP
            WHERE delivery_id = ?
            """,
            (delivery_id,),
        )

        connection.execute(
            """
            UPDATE reviewed_commits
            SET status = 'completed',
                updated_at = CURRENT_TIMESTAMP
            WHERE pr_number = ? AND head_sha = ?
            """,
            (pr_number, head_sha),
        )


def fail_review(delivery_id: str, pr_number: int, head_sha: str):
    with get_db() as connection:
        connection.execute(
            """
            UPDATE webhook_events
            SET status = 'failed',
                updated_at = CURRENT_TIMESTAMP
            WHERE delivery_id = ?
            """,
            (delivery_id,),
        )

        connection.execute(
            """
            UPDATE reviewed_commits
            SET status = 'failed',
                updated_at = CURRENT_TIMESTAMP
            WHERE pr_number = ? AND head_sha = ?
            """,
            (pr_number, head_sha),
        )


def process_pull_request_review(
    pr_number: int,
    delivery_id: str,
    commit_key: tuple,
):
    head_sha = commit_key[1]

    try:
        print(
            f"Starting background review for PR #{pr_number}",
            flush=True,
        )

        result = review_pull_request(pr_number)
        comments = build_review_comments(result)

        if not comments:
            print(
                f"Review completed. No eligible findings for PR #{pr_number}",
                flush=True,
            )
        else:
            response = post_pull_request_review(
                pr_number=pr_number,
                commit_id=result["head_sha"],
                comments=comments,
            )

            print(
                f"Review published for PR #{pr_number}: "
                f"{len(comments)} comments. "
                f"{response.get('html_url')}",
                flush=True,
            )

        complete_review(delivery_id, pr_number, head_sha)

    except Exception as exc:
        print(
            f"Background review failed for PR #{pr_number}: {exc}",
            flush=True,
        )

        try:
            fail_review(delivery_id, pr_number, head_sha)
        except Exception as status_exc:
            print(
                f"Failed to update review status in database "
                f"for PR #{pr_number}: {status_exc}",
                flush=True,
            )


@app.get("/")
def health_check():
    return {"status": "AI Code Review Agent is running"}


@app.post("/webhook")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
):
    payload = await request.body()

    signature = request.headers.get("X-Hub-Signature-256", "")

    if not verify_signature(payload, signature):
        raise HTTPException(
            status_code=401,
            detail="Invalid webhook signature",
        )

    event = request.headers.get("X-GitHub-Event")

    if event != "pull_request":
        return {"message": "Event ignored"}

    delivery_id = request.headers.get("X-GitHub-Delivery")

    if not delivery_id:
        raise HTTPException(
            status_code=400,
            detail="Missing GitHub delivery ID",
        )

    try:
        data = json.loads(payload)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(
            status_code=400,
            detail="Invalid JSON payload",
        )

    if not isinstance(data, dict):
        raise HTTPException(
            status_code=400,
            detail="Invalid webhook payload",
        )

    action = data.get("action")

    if action not in ["opened", "synchronize", "reopened"]:
        return {"message": "Pull request action ignored"}

    # Fail closed if the repository allowlist is not configured.
    if not GITHUB_REPOSITORY:
        raise HTTPException(
            status_code=500,
            detail="Repository allowlist is not configured",
        )

    repository = data.get("repository")

    if not isinstance(repository, dict):
        raise HTTPException(
            status_code=400,
            detail="Invalid repository data",
        )

    repository_full_name = repository.get("full_name")

    if (
        not isinstance(repository_full_name, str)
        or repository_full_name.count("/") != 1
        or any(not part.strip() for part in repository_full_name.split("/"))
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid repository data",
        )

    if repository_full_name.casefold() != GITHUB_REPOSITORY.strip().casefold():
        raise HTTPException(
            status_code=403,
            detail="Repository is not authorized",
        )

    pull_request = data.get("pull_request")

    if not isinstance(pull_request, dict):
        raise HTTPException(
            status_code=400,
            detail="Invalid pull request data",
        )

    head = pull_request.get("head")

    if not isinstance(head, dict):
        raise HTTPException(
            status_code=400,
            detail="Invalid pull request data",
        )

    pr_number = pull_request.get("number")
    head_sha = head.get("sha")

    if (
        isinstance(pr_number, bool)
        or not isinstance(pr_number, int)
        or pr_number <= 0
        or not isinstance(head_sha, str)
        or not head_sha.strip()
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid pull request data",
        )

    result = claim_review(delivery_id, pr_number, head_sha)

    if result == "delivery_completed":
        print("Duplicate rejected: delivery already completed", flush=True)
        return {"message": "Delivery already completed"}

    if result == "delivery_processing":
        print("Duplicate rejected: delivery already processing", flush=True)
        return {"message": "Delivery already being processed"}

    if result == "commit_completed":
        print("Duplicate rejected: commit already reviewed", flush=True)
        return {"message": "This commit has already been reviewed"}

    if result == "commit_processing":
        print("Duplicate rejected: commit already processing", flush=True)
        return {"message": "This commit is already being reviewed"}

    print(
        f"Accepted PR event: #{pr_number}, action: {action}",
        flush=True,
    )

    background_tasks.add_task(
        process_pull_request_review,
        pr_number,
        delivery_id,
        (pr_number, head_sha),
    )

    return {
        "message": "Pull request review queued",
        "pr_number": pr_number,
    }
