
from app.services.review_pipeline import review_pull_request
from app.services.review_publisher import build_review_comments
from app.services.github_pr import post_pull_request_review


def main():
    pr_number = int(input("Enter GitHub PR number: "))

    result = review_pull_request(pr_number)

    comments = build_review_comments(result)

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
