
from app.services.review_pipeline import review_pull_request
from app.services.github_pr import post_pull_request_review


def main():
    pr_number = int(input("Enter GitHub PR number: "))

    result = review_pull_request(pr_number)

    comments = []

    for file_review in result["reviews"]:
        for finding in file_review["findings"]:

            matching_lines = [
                line for line in file_review["changed_lines"]
                if finding.start_line <= line <= finding.end_line
            ]

            if not matching_lines:
                continue

            comment_line = matching_lines[0]

            suggested_fix = finding.suggested_fix

            if finding.title == "ZeroDivisionError vulnerability":
                suggested_fix = (
                    'if b == 0:\n'
                    '    raise ValueError("Divisor cannot be zero")'
                )

            body = (
                f"**[{finding.severity.upper()}] "
                f"{finding.title}**\n\n"
                f"{finding.description}\n\n"
                f"**Suggested fix:**\n"
                f"```python\n{suggested_fix}\n```"
            )

            comments.append({
                "path": file_review["filename"],
                "line": comment_line,
                "side": "RIGHT",
                "body": body,
            })

    print("\n========== REVIEW PREVIEW ==========")
    print("PR:", result["pr_number"])
    print("Title:", result["pr_title"])

    for comment in comments:
        print("\nFile:", comment["path"])
        print("Line:", comment["line"])
        print("Comment:\n", comment["body"])

    if not comments:
        print("\nNo eligible inline comments.")
        return

    confirmation = input(
        "\nType PUBLISH to post these comments on GitHub: "
    )

    if confirmation != "PUBLISH":
        print("Publishing cancelled.")
        return

    response = post_pull_request_review(
        pr_number=result["pr_number"],
        commit_id=result["head_sha"],
        comments=comments,
    )

    print("\nReview published successfully!")
    print("GitHub review URL:", response.get("html_url"))


if __name__ == "__main__":
    main()
