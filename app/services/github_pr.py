
import base64
from urllib.parse import quote

import httpx

from app.core.github_auth import get_installation_token


OWNER = "AdityaPandey2004"
REPO = "ai-code-review-agent"
GITHUB_API = "https://api.github.com"


def get_headers():
    token = get_installation_token()

    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def get_pull_request(pr_number):
    url = f"{GITHUB_API}/repos/{OWNER}/{REPO}/pulls/{pr_number}"

    response = httpx.get(
        url,
        headers=get_headers(),
        timeout=20,
    )
    response.raise_for_status()

    return response.json()


def get_pull_request_files(pr_number):
    url = (
        f"{GITHUB_API}/repos/{OWNER}/{REPO}/pulls/"
        f"{pr_number}/files"
    )

    headers = get_headers()
    all_files = []
    page = 1

    while True:
        response = httpx.get(
            url,
            headers=headers,
            params={
                "per_page": 100,
                "page": page,
            },
            timeout=20,
        )
        response.raise_for_status()

        files = response.json()
        all_files.extend(files)

        if len(files) < 100:
            break

        page += 1

    return all_files

def get_file_content(pr_number, file_path):
    pr = get_pull_request(pr_number)
    head_sha = pr["head"]["sha"]

    encoded_path = quote(file_path, safe="/")

    url = (
        f"{GITHUB_API}/repos/{OWNER}/{REPO}/contents/"
        f"{encoded_path}"
    )

    response = httpx.get(
        url,
        headers=get_headers(),
        params={"ref": head_sha},
        timeout=20,
    )
    response.raise_for_status()

    file_data = response.json()

    content = base64.b64decode(file_data["content"])

    return content.decode("utf-8")


def post_pull_request_review(pr_number, commit_id, comments):
    url = (
        f"{GITHUB_API}/repos/{OWNER}/{REPO}/pulls/"
        f"{pr_number}/reviews"
    )

    payload = {
        "commit_id": commit_id,
        "event": "COMMENT",
        "comments": comments,
    }

    response = httpx.post(
        url,
        headers=get_headers(),
        json=payload,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()