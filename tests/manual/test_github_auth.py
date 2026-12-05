
from app.core.github_auth import get_installation_token
import httpx

def main():
    token = get_installation_token()

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    response = httpx.get(
        "https://api.github.com/repos/AdityaPandey2004/ai-code-review-agent",
        headers=headers,
        timeout=20,
    )

    response.raise_for_status()

    repository = response.json()

    print("GitHub authentication successful!")
    print("Repository:", repository["full_name"])
    print("Private:", repository["private"])
    print("Installation token works!")

if __name__ == "__main__":
    main()
