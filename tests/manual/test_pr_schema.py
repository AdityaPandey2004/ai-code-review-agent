
from app.services.github_pr import (
    get_pull_request,
    get_pull_request_files,
)

from app.schemas.pull_request import (
    PullRequestInfo,
    ChangedFile,
)


def main():
    pr = get_pull_request(1)

    pr_info = PullRequestInfo(
        number=pr["number"],
        title=pr["title"],
        author=pr["user"]["login"],
        state=pr["state"],
        base_branch=pr["base"]["ref"],
        head_branch=pr["head"]["ref"],
    )

    files = get_pull_request_files(1)

    changed_files = [
        ChangedFile(
            filename=file["filename"],
            status=file["status"],
            additions=file["additions"],
            deletions=file["deletions"],
            changes=file["changes"],
            patch=file.get("patch"),
        )
        for file in files
    ]

    print("\nValidated Pull Request:")
    print(pr_info.model_dump())

    print("\nValidated Changed Files:")
    for file in changed_files:
        print(file.model_dump())


if __name__ == "__main__":
    main()
