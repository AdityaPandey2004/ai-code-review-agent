
import os
import time
from pathlib import Path

import httpx
import jwt
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

APP_ID = os.getenv("GITHUB_APP_ID")
PRIVATE_KEY_PATH = os.getenv("GITHUB_PRIVATE_KEY_PATH")
GITHUB_ACCOUNT = os.getenv("GITHUB_ACCOUNT")

GITHUB_API = "https://api.github.com"


def create_app_jwt():
    if not APP_ID or not PRIVATE_KEY_PATH:
        raise RuntimeError("Missing GitHub App configuration in .env")

    key_path = PROJECT_ROOT / PRIVATE_KEY_PATH

    if not key_path.exists():
        raise FileNotFoundError(f"Private key not found: {key_path}")

    private_key = key_path.read_text()

    now = int(time.time())

    payload = {
        "iat": now - 60,
        "exp": now + 540,
        "iss": APP_ID,
    }

    return jwt.encode(payload, private_key, algorithm="RS256")


def get_installation_token():
    if not GITHUB_ACCOUNT:
        raise RuntimeError("GITHUB_ACCOUNT is missing from .env")

    app_jwt = create_app_jwt()

    headers = {
        "Authorization": f"Bearer {app_jwt}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    with httpx.Client(timeout=20) as client:
        response = client.get(
            f"{GITHUB_API}/app/installations",
            headers=headers,
        )
        response.raise_for_status()

        installations = response.json()

        installation = next(
            (
                item for item in installations
                if item["account"]["login"].lower()
                == GITHUB_ACCOUNT.lower()
            ),
            None,
        )

        if installation is None:
            raise RuntimeError(
                "No installation found for this GitHub account."
            )

        installation_id = installation["id"]

        token_response = client.post(
            f"{GITHUB_API}/app/installations/"
            f"{installation_id}/access_tokens",
            headers=headers,
        )
        token_response.raise_for_status()

        return token_response.json()["token"]
