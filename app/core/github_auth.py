
import os
import threading
import time
from datetime import datetime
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
TOKEN_REFRESH_BUFFER_SECONDS = 300
DEFAULT_TOKEN_TTL_SECONDS = 3600

_token_lock = threading.Lock()
_cached_token: dict[str, object] = {
    "account": None,
    "token": None,
    "expires_at": 0.0,
}


def clear_token_cache() -> None:
    with _token_lock:
        _cached_token["account"] = None
        _cached_token["token"] = None
        _cached_token["expires_at"] = 0.0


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


def _parse_expires_at(expires_at_raw: object, now: float) -> float:
    if isinstance(expires_at_raw, str) and expires_at_raw.strip():
        try:
            normalized = expires_at_raw.replace("Z", "+00:00")
            return datetime.fromisoformat(normalized).timestamp()
        except ValueError:
            pass
    return now + DEFAULT_TOKEN_TTL_SECONDS


def get_installation_token():
    if not GITHUB_ACCOUNT:
        raise RuntimeError("GITHUB_ACCOUNT is missing from .env")

    now = time.time()
    with _token_lock:
        cached_account = _cached_token["account"]
        cached_token = _cached_token["token"]
        expires_at = float(_cached_token["expires_at"])
        if (
            isinstance(cached_token, str)
            and cached_account == GITHUB_ACCOUNT.lower()
            and now < (expires_at - TOKEN_REFRESH_BUFFER_SECONDS)
        ):
            return cached_token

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

        token_data = token_response.json()
        token = token_data["token"]
        expires_at = _parse_expires_at(
            token_data.get("expires_at"),
            time.time(),
        )

        with _token_lock:
            _cached_token["account"] = GITHUB_ACCOUNT.lower()
            _cached_token["token"] = token
            _cached_token["expires_at"] = expires_at

        return token
