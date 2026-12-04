import pytest
from pydantic import ValidationError

from app.schemas.review import (
    ReviewCategory,
    ReviewSeverity,
    ReviewFinding,
    ReviewResult,
)


def valid_finding():
    return {
        "category": "bug",
        "severity": "high",
        "title": "Division by zero",
        "description": "The function can divide by zero when input is empty.",
        "suggested_fix": "Check the denominator before division.",
        "confidence": 0.9,
        "start_line": 5,
        "end_line": 7,
    }


def test_valid_review_finding():
    finding = ReviewFinding(**valid_finding())

    assert finding.category == ReviewCategory.BUG
    assert finding.severity == ReviewSeverity.HIGH
    assert finding.start_line == 5
    assert finding.end_line == 7


def test_default_confidence():
    data = valid_finding()
    del data["confidence"]

    finding = ReviewFinding(**data)

    assert finding.confidence == 0.7


def test_invalid_category():
    data = valid_finding()
    data["category"] = "invalid_category"

    with pytest.raises(ValidationError):
        ReviewFinding(**data)


def test_invalid_severity():
    data = valid_finding()
    data["severity"] = "invalid_severity"

    with pytest.raises(ValidationError):
        ReviewFinding(**data)


@pytest.mark.parametrize("confidence", [-0.1, 1.1])
def test_confidence_out_of_range(confidence):
    data = valid_finding()
    data["confidence"] = confidence

    with pytest.raises(ValidationError):
        ReviewFinding(**data)


def test_invalid_line_range():
    data = valid_finding()
    data["start_line"] = 10
    data["end_line"] = 5

    with pytest.raises(ValidationError):
        ReviewFinding(**data)


def test_invalid_short_title():
    data = valid_finding()
    data["title"] = "AB"

    with pytest.raises(ValidationError):
        ReviewFinding(**data)


def test_valid_review_result():
    result = ReviewResult(
        findings=[valid_finding()],
        summary="One high severity bug was detected.",
        overall_risk="high",
    )

    assert len(result.findings) == 1
    assert result.overall_risk == ReviewSeverity.HIGH


def test_review_result_defaults():
    result = ReviewResult(
        summary="No significant issues were detected."
    )

    assert result.findings == []
    assert result.overall_risk == ReviewSeverity.LOW