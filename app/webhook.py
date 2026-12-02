
import os
import hmac
import hashlib
import json

from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks

from app.services.review_pipeline import review_pull_request
from app.services.review_publisher import build_review_comments
from app.services.github_pr import post_pull_request_review

load_dotenv()

app = FastAPI(title="AI Code Review Agent")

WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET")

# In-memory duplicate protection
active_deliveries = set()
completed_deliveries = set()

active_commits = set()
completed_commits = set()


def verify_signature(payload: bytes, signature: str):
    if not WEBHOOK_SECRET or not signature:
        return False

    expected_signature = "sha256=" + hmac.new(
        WEBHOOK_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected_signature, signature)


def process_pull_request_review(
    pr_number: int,
    delivery_id: str,
    commit_key: tuple,
):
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

        completed_deliveries.add(delivery_id)
        completed_commits.add(commit_key)

    except Exception as exc:
        print(
            f"Background review failed for PR #{pr_number}: {exc}",
            flush=True,
        )

    finally:
        active_deliveries.discard(delivery_id)
        active_commits.discard(commit_key)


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

    data = json.loads(payload)
    action = data.get("action")

    if action not in ["opened", "synchronize", "reopened"]:
        return {"message": "Pull request action ignored"}

    pr_number = data["pull_request"]["number"]
    head_sha = data["pull_request"]["head"]["sha"]

    commit_key = (pr_number, head_sha)

    if delivery_id in completed_deliveries:
        return {"message": "Delivery already completed"}

    if delivery_id in active_deliveries:
        return {"message": "Delivery already being processed"}

    if commit_key in completed_commits:
        return {"message": "This commit has already been reviewed"}

    if commit_key in active_commits:
        return {"message": "This commit is already being reviewed"}

    active_deliveries.add(delivery_id)
    active_commits.add(commit_key)

    print(
        f"Accepted PR event: #{pr_number}, action: {action}",
        flush=True,
    )

    background_tasks.add_task(
        process_pull_request_review,
        pr_number,
        delivery_id,
        commit_key,
    )

    return {
        "message": "Pull request review queued",
        "pr_number": pr_number,
    }
