
import base64
import os
from urllib.parse import quote

import httpx
from dotenv import load_dotenv

from app.core.github_auth import get_installation_token


load_dotenv()

GITHUB_API = "https://api.github.com"


class UnsupportedFileError(ValueError):
    """Raised when a file cannot be decoded as UTF-8 text from GitHub."""


def get_repository(repository: str | None = None) -> tuple[str, str]:
    repo_full_name = (
        repository
        if repository is not None
        else os.getenv("GITHUB_REPOSITORY")
    )

    if not isinstance(repo_full_name, str):
        raise RuntimeError("GITHUB_REPOSITORY is not configured")

    parts = [part.strip() for part in repo_full_name.strip().split("/")]

    if len(parts) != 2 or not all(parts):
        raise RuntimeError(
            "GITHUB_REPOSITORY must be configured as 'owner/repo'"
        )

    return parts[0], parts[1]


def get_headers():
    token = get_installation_token()

    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def get_pull_request(pr_number: int, repository: str | None = None):
    owner, repo = get_repository(repository)
    url = f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}"

    response = httpx.get(
        url,
        headers=get_headers(),
        timeout=20,
    )
    response.raise_for_status()

    return response.json()


def get_pull_request_files(pr_number: int, repository: str | None = None):
    owner, repo = get_repository(repository)
    url = f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}/files"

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





def get_file_content(
    pr_number: int,
    file_path: str,
    ref: str | None = None,
    repository: str | None = None,
) -> str:
    owner, repo = get_repository(repository)

    if ref is None:
        pr = (
            get_pull_request(pr_number)
            if repository is None
            else get_pull_request(pr_number, repository=repository)
        )
        ref = pr["head"]["sha"]

    encoded_path = quote(file_path, safe="/")
    url = f"{GITHUB_API}/repos/{owner}/{repo}/contents/{encoded_path}"

    response = httpx.get(
        url,
        headers=get_headers(),
        params={"ref": ref},
        timeout=20,
    )
    response.raise_for_status()

    file_data = response.json()

    encoding = file_data.get("encoding", "base64")
    raw_content = file_data.get("content")

    if encoding != "base64" or not isinstance(raw_content, str):
        raise UnsupportedFileError(
            f"Unsupported or missing file content for {file_path} "
            f"(encoding={encoding})"
        )

    file_size = file_data.get("size")
    if isinstance(file_size, int) and file_size > 1_000_000:
        raise UnsupportedFileError(
            f"File exceeds the 1 MB review limit: {file_path}"
        )

    # GitHub may wrap Base64 content across multiple lines.
    # Remove whitespace before strict Base64 validation.
    normalized_content = "".join(raw_content.split())

    try:
        content = base64.b64decode(
            normalized_content,
            validate=True,
        )
    except (ValueError, base64.binascii.Error) as exc:
        raise UnsupportedFileError(
            f"Invalid base64 content for {file_path}"
        ) from exc

    if len(content) > 1_000_000:
        raise UnsupportedFileError(
            f"Decoded file exceeds the 1 MB review limit: {file_path}"
        )

    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UnsupportedFileError(
            f"File {file_path} is not valid UTF-8 text"
        ) from exc


def post_pull_request_review(
    pr_number: int,
    commit_id: str,
    comments: list[dict],
    repository: str | None = None,
):
    owner, repo = get_repository(repository)
    url = f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}/reviews"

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

    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        print(
            f"GitHub review submission failed ({exc.response.status_code}): "
            f"{exc.response.text}",
            flush=True,
        )
        raise

    return response.json()
