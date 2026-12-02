
import os
import hmac
import hashlib
import json

from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException

from app.services.review_pipeline import review_pull_request
from app.services.review_publisher import build_review_comments
from app.services.github_pr import post_pull_request_review

load_dotenv()

app = FastAPI(title="AI Code Review Agent")

WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET")


def verify_signature(payload: bytes, signature: str):

    if not WEBHOOK_SECRET or not signature:
        return False

    expected_signature = "sha256=" + hmac.new(
        WEBHOOK_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected_signature, signature)


@app.get("/")
def health_check():
    return {"status": "AI Code Review Agent is running"}


@app.post("/webhook")
async def github_webhook(request: Request):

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

    data = json.loads(payload)

    action = data.get("action")

    if action not in ["opened", "synchronize", "reopened"]:
        return {"message": "Pull request action ignored"}

    pr_number = data["pull_request"]["number"]

    print(f"Received PR event: #{pr_number}, action: {action}", flush=True)

    result = review_pull_request(pr_number)

    comments = build_review_comments(result)

    if not comments:
        return {
            "message": "Review completed. No eligible findings.",
            "pr_number": pr_number,
        }

    response = post_pull_request_review(
        pr_number=pr_number,
        commit_id=result["head_sha"],
        comments=comments,
    )

    print(f"Review published for PR #{pr_number}", flush=True)

    return {
        "message": "Review published successfully",
        "pr_number": pr_number,
        "comments_posted": len(comments),
        "review_url": response.get("html_url"),
    }
