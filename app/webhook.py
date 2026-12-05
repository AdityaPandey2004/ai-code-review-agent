
import os
import hmac
import hashlib
import json
import sqlite3
import uuid

from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from contextlib import asynccontextmanager, contextmanager

from app.services.review_pipeline import review_pull_request
from app.services.review_publisher import build_review_comments
from app.services.github_pr import post_pull_request_review


load_dotenv()


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    reset_stale_processing_reviews()
    yield


app = FastAPI(
    max_body_size=25 * 1024 * 1024,
    lifespan=lifespan,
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



def reset_stale_processing_reviews():
    stale_threshold = f"-{STALE_AFTER_MINUTES} minutes"

    with get_db() as connection:
        for table in ["webhook_events", "reviewed_commits"]:
            connection.execute(
                f"""
                UPDATE {table}
                SET status = 'failed',
                    updated_at = CURRENT_TIMESTAMP
                WHERE status = 'processing'
                  AND datetime(updated_at) <= datetime('now', ?)
                """,
                (stale_threshold,),
            )

def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
    }


def initialize_database():
    with get_db() as connection:
        connection.execute("PRAGMA journal_mode=WAL")

        connection.execute("""
            CREATE TABLE IF NOT EXISTS webhook_events (
                delivery_id TEXT PRIMARY KEY,
                repository TEXT NOT NULL DEFAULT '',
                pr_number INTEGER NOT NULL,
                head_sha TEXT NOT NULL,
                claim_token TEXT,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS reviewed_commits (
                repository TEXT NOT NULL DEFAULT '',
                pr_number INTEGER NOT NULL,
                head_sha TEXT NOT NULL,
                claim_token TEXT,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (repository, pr_number, head_sha)
            )
        """)

        # Migrate existing databases that don't have updated_at or repository.
        event_columns = _table_columns(connection, "webhook_events")
        if "repository" not in event_columns:
            connection.execute(
                "ALTER TABLE webhook_events ADD COLUMN repository TEXT NOT NULL DEFAULT ''"
            )

        commit_columns = _table_columns(connection, "reviewed_commits")
        if "repository" not in commit_columns:
            has_updated_at = "updated_at" in commit_columns
            updated_expr = (
                "COALESCE(updated_at, CURRENT_TIMESTAMP)"
                if has_updated_at
                else "CURRENT_TIMESTAMP"
            )
            connection.execute("""
                CREATE TABLE reviewed_commits_migrated (
                    repository TEXT NOT NULL DEFAULT '',
                    pr_number INTEGER NOT NULL,
                    head_sha TEXT NOT NULL,
                    claim_token TEXT,
                    status TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (repository, pr_number, head_sha)
                )
            """)
            connection.execute(f"""
                INSERT INTO reviewed_commits_migrated
                (repository, pr_number, head_sha, status, updated_at)
                SELECT '', pr_number, head_sha, status, {updated_expr}
                FROM reviewed_commits
            """)
            connection.execute("DROP TABLE reviewed_commits")
            connection.execute(
                "ALTER TABLE reviewed_commits_migrated RENAME TO reviewed_commits"
            )

        for table in ["webhook_events", "reviewed_commits"]:
            columns = _table_columns(connection, table)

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
        for table in ["webhook_events", "reviewed_commits"]:
            columns = _table_columns(connection, table)

            if "claim_token" not in columns:
                connection.execute(
                    f"ALTER TABLE {table} ADD COLUMN claim_token TEXT"
                )


def verify_signature(payload: bytes, signature: str):
    if not WEBHOOK_SECRET or not signature:
        return False

    expected_signature = "sha256=" + hmac.new(
        WEBHOOK_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected_signature, signature)


def _normalize_repository(repository: str | None) -> str:
    return (repository or "").strip().casefold()


def claim_review(
    delivery_id: str,
    pr_number: int,
    head_sha: str,
    repository: str = "",
    claim_token: str | None = None,
):
    repo_key = _normalize_repository(repository)
    claim_token = claim_token or uuid.uuid4().hex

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
            WHERE repository = ? AND pr_number = ? AND head_sha = ?
            """,
            (stale_threshold, repo_key, pr_number, head_sha),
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
                SET repository = ?,
                    pr_number = ?,
                    head_sha = ?,
                    claim_token = ?,
                    status = 'processing',
                    updated_at = CURRENT_TIMESTAMP
                WHERE delivery_id = ?
                """,
                (repo_key, pr_number, head_sha, claim_token, delivery_id),
            )
        else:
            connection.execute(
                """
                INSERT INTO webhook_events
                (delivery_id, repository, pr_number, head_sha,
                 claim_token, status, updated_at)
                VALUES (?, ?, ?, ?, ?, 'processing', CURRENT_TIMESTAMP)
                """,
                (delivery_id, repo_key, pr_number, head_sha, claim_token),
            )

        if existing_commit:
            connection.execute(
                """
                UPDATE reviewed_commits
                SET claim_token = ?,
                    status = 'processing',
                    updated_at = CURRENT_TIMESTAMP
                WHERE repository = ? AND pr_number = ? AND head_sha = ?
                """,
                (claim_token, repo_key, pr_number, head_sha),
            )
        else:
            connection.execute(
                """
                INSERT INTO reviewed_commits
                (repository, pr_number, head_sha, claim_token, status, updated_at)
                VALUES (?, ?, ?, ?, 'processing', CURRENT_TIMESTAMP)
                """,
                (repo_key, pr_number, head_sha, claim_token),
            )

        return "claimed"

def _resolve_event_repository(
    connection: sqlite3.Connection,
    delivery_id: str,
    repository: str | None,
) -> str:
    if repository is not None:
        return _normalize_repository(repository)
    row = connection.execute(
        "SELECT repository FROM webhook_events WHERE delivery_id = ?",
        (delivery_id,),
    ).fetchone()
    return row["repository"] if row is not None else ""



def _resolve_event_repository(
    connection: sqlite3.Connection,
    delivery_id: str,
    repository: str | None,
) -> str:
    if repository is not None:
        return _normalize_repository(repository)

    row = connection.execute(
        "SELECT repository FROM webhook_events WHERE delivery_id = ?",
        (delivery_id,),
    ).fetchone()

    return row["repository"] if row is not None else ""


def owns_claim(
    delivery_id: str,
    pr_number: int,
    head_sha: str,
    claim_token: str,
    repository: str | None = None,
) -> bool:
    with get_db() as connection:
        repo_key = _resolve_event_repository(
            connection, delivery_id, repository
        )

        event = connection.execute(
            """
            SELECT 1
            FROM webhook_events
            WHERE delivery_id = ?
              AND claim_token = ?
              AND status = 'processing'
            """,
            (delivery_id, claim_token),
        ).fetchone()

        commit = connection.execute(
            """
            SELECT 1
            FROM reviewed_commits
            WHERE repository = ?
              AND pr_number = ?
              AND head_sha = ?
              AND claim_token = ?
              AND status = 'processing'
            """,
            (repo_key, pr_number, head_sha, claim_token),
        ).fetchone()

        return event is not None and commit is not None


def _set_review_status(
    delivery_id: str,
    pr_number: int,
    head_sha: str,
    claim_token: str,
    status: str,
    repository: str | None = None,
) -> bool:
    with get_db() as connection:
        repo_key = _resolve_event_repository(
            connection, delivery_id, repository
        )

        event_cursor = connection.execute(
            """
            UPDATE webhook_events
            SET status = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE delivery_id = ?
              AND claim_token = ?
              AND status = 'processing'
            """,
            (status, delivery_id, claim_token),
        )

        commit_cursor = connection.execute(
            """
            UPDATE reviewed_commits
            SET status = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE repository = ?
              AND pr_number = ?
              AND head_sha = ?
              AND claim_token = ?
              AND status = 'processing'
            """,
            (status, repo_key, pr_number, head_sha, claim_token),
        )

        return event_cursor.rowcount == 1 and commit_cursor.rowcount == 1


def complete_review(
    delivery_id: str,
    pr_number: int,
    head_sha: str,
    claim_token: str,
    repository: str | None = None,
):
    return _set_review_status(
        delivery_id,
        pr_number,
        head_sha,
        claim_token,
        "completed",
        repository=repository,
    )


def fail_review(
    delivery_id: str,
    pr_number: int,
    head_sha: str,
    claim_token: str,
    repository: str | None = None,
):
    return _set_review_status(
        delivery_id,
        pr_number,
        head_sha,
        claim_token,
        "failed",
        repository=repository,
    )

def process_pull_request_review(
    pr_number: int,
    delivery_id: str,
    commit_key: tuple,
    claim_token: str,
):
    head_sha = commit_key[1]

    try:
        print(
            f"Starting background review for PR #{pr_number}",
            flush=True,
        )

        result = review_pull_request(
            pr_number,
            expected_head_sha=head_sha,
        )

        if not owns_claim(
            delivery_id, pr_number, head_sha, claim_token
        ):
            print(
                f"Review worker lost ownership of PR #{pr_number}; "
                "skipping publication",
                flush=True,
            )
            return

        if result.get("superseded"):
            print(
                f"Skipped superseded commit {head_sha} for PR #{pr_number}",
                flush=True,
            )
        else:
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

        try:
            updated = complete_review(
                delivery_id, pr_number, head_sha, claim_token
            )
            if not updated:
                print(
                    f"Could not mark PR #{pr_number} completed: "
                    "claim ownership changed",
                    flush=True,
                )
        except Exception as status_exc:
            print(
                f"Failed to mark review completed in database "
                f"for PR #{pr_number}: {status_exc}",
                flush=True,
            )

    except Exception as exc:
        print(
            f"Background review failed for PR #{pr_number}: {exc}",
            flush=True,
        )

        try:
            fail_review(
                delivery_id, pr_number, head_sha, claim_token
            )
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

    claim_token = uuid.uuid4().hex

    result = claim_review(
        delivery_id,
        pr_number,
        head_sha,
        repository=repository_full_name,
        claim_token=claim_token,
    )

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
        claim_token,
    )

    return {
        "message": "Pull request review queued",
        "pr_number": pr_number,
    }
