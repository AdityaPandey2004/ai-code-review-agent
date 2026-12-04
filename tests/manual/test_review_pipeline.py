
from app.services.review_pipeline import review_pull_request


def main():
    pr_number = int(input("Enter GitHub PR number: "))

    result = review_pull_request(pr_number)

    print("\n========== PR CODE REVIEW ==========")
    print("PR:", result["pr_number"])
    print("Title:", result["pr_title"])

    for file_review in result["reviews"]:

        print("\nFile:", file_review["filename"])
        print("Changed lines:", file_review["changed_lines"])

        if not file_review["findings"]:
            print("No issues found.")
            continue

        for finding in file_review["findings"]:
            print("\nCategory:", finding.category)
            print("Severity:", finding.severity)
            print("Title:", finding.title)
            print("Description:", finding.description)
            print("Suggested fix:", finding.suggested_fix)
            print(
                "Lines:",
                finding.start_line,
                "-",
                finding.end_line,
            )


if __name__ == "__main__":
    main()
