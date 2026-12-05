from app.schemas.review import ReviewFinding
from app.services.review_publisher import build_review_comments


def create_finding(start_line=2, end_line=4):
    return ReviewFinding(
        category="bug",
        severity="high",
        title="Potential division error",
        description="This operation may fail for certain inputs.",
        suggested_fix="Validate the input before proceeding.",
        confidence=0.9,
        start_line=start_line,
        end_line=end_line,
    )


def test_build_review_comment():
    finding = create_finding()

    result = {
        "reviews": [
            {
                "filename": "app/example.py",
                "findings": [finding],
                "changed_lines": [2, 3, 4],
            }
        ]
    }

    comments = build_review_comments(result)

    assert len(comments) == 1
    assert comments[0]["path"] == "app/example.py"
    assert comments[0]["line"] == 2
    assert comments[0]["side"] == "RIGHT"
    assert "Potential division error" in comments[0]["body"]
    assert "Validate the input before proceeding." in comments[0]["body"]


def test_skip_finding_outside_changed_lines():
    finding = create_finding(start_line=2, end_line=4)

    result = {
        "reviews": [
            {
                "filename": "app/example.py",
                "findings": [finding],
                "changed_lines": [8, 9, 10],
            }
        ]
    }

    comments = build_review_comments(result)

    assert comments == []


def test_comment_uses_first_matching_changed_line():
    finding = create_finding(start_line=2, end_line=5)

    result = {
        "reviews": [
            {
                "filename": "app/example.py",
                "findings": [finding],
                "changed_lines": [4, 2, 8],
            }
        ]
    }

    comments = build_review_comments(result)

    assert len(comments) == 1
    assert comments[0]["line"] == 4


def test_build_comments_for_multiple_files():
    finding_one = create_finding(start_line=2, end_line=3)
    finding_two = create_finding(start_line=10, end_line=12)

    result = {
        "reviews": [
            {
                "filename": "app/first.py",
                "findings": [finding_one],
                "changed_lines": [2],
            },
            {
                "filename": "app/second.py",
                "findings": [finding_two],
                "changed_lines": [11],
            },
        ]
    }

    comments = build_review_comments(result)

    assert len(comments) == 2
    assert comments[0]["path"] == "app/first.py"
    assert comments[1]["path"] == "app/second.py"
    assert comments[1]["line"] == 11


def test_empty_reviews():
    result = {"reviews": []}

    comments = build_review_comments(result)

    assert comments == []

def test_preserve_ai_suggested_fix_for_zero_division_finding():
    finding = create_finding()
    finding.title = "ZeroDivisionError vulnerability"

    result = {
        "reviews": [
            {
                "filename": "app/example.py",
                "findings": [finding],
                "changed_lines": [2, 3, 4],
            }
        ]
    }

    comments = build_review_comments(result)

    assert len(comments) == 1
    assert "Validate the input before proceeding." in comments[0]["body"]
    assert "Divisor cannot be zero" not in comments[0]["body"]
