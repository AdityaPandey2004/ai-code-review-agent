from app.services.review_pipeline import (
    review_pull_request,
    build_review_source,
)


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

def test_build_review_source_keeps_changed_function_and_line_numbers():
    source = (
        "def first():\n"
        "    return 1\n"
        "\n"
        "def second():\n"
        "    return 2\n"
    )

    result = build_review_source(source, changed_lines=[5])

    assert "def first():" in result
    assert "return 1" not in result
    assert "def second():" in result
    assert "return 2" in result

    # Original line positions must remain unchanged.
    assert result.splitlines()[3] == "def second():"


def test_build_review_source_falls_back_for_module_level_changes():
    source = (
        "VALUE = 10\n"
        "\n"
        "def calculate():\n"
        "    return VALUE\n"
    )

    result = build_review_source(source, changed_lines=[1])

    assert result == source


def test_build_review_source_falls_back_for_class_methods():
    source = (
        "class Calculator:\n"
        "    def add(self, a, b):\n"
        "        return a + b\n"
    )

    result = build_review_source(source, changed_lines=[3])

    assert result == source