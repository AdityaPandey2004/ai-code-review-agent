
from app.services.github_pr import (
    get_pull_request,
    get_pull_request_files,
)


def main():
    pr_number = 1

    pr = get_pull_request(pr_number)

    print("\n--- PULL REQUEST DETAILS ---")
    print("Title:", pr["title"])
    print("Author:", pr["user"]["login"])
    print("State:", pr["state"])
    print("Base branch:", pr["base"]["ref"])
    print("Source branch:", pr["head"]["ref"])

    files = get_pull_request_files(pr_number)

    print("\n--- CHANGED FILES ---")

    for file in files:
        print("\nFilename:", file["filename"])
        print("Status:", file["status"])
        print("Changes:", file["changes"])
        print("\nDiff:")
        print(file.get("patch", "No patch available"))


if __name__ == "__main__":
    main()
