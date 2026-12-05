
from app.services.ai_reviewer import review_code


def main():
    sample_code = """def divide(a, b):
    return a / b
"""

    result = review_code(
        source_code=sample_code,
        filename="sample_average.py",
    )

    print("\n--- GEMINI CODE REVIEW ---")

    if not result.findings:
        print("No issues found.")

    for finding in result.findings:
        print("\nCategory:", finding.category)
        print("Severity:", finding.severity)
        print("Title:", finding.title)
        print("Description:", finding.description)
        print("Suggested fix:", finding.suggested_fix)
        print("Lines:", finding.start_line, "-", finding.end_line)


if __name__ == "__main__":
    main()

# Testing GitHub PR webhook integration
