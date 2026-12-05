
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.services.review_pipeline import review_pull_request


@pytest.fixture
def mock_pr():
    return {
        "head": {"sha": "abc123"},
        "title": "Test pull request",
    }


@pytest.fixture
def mock_files():
    return [
        {
            "filename": "app/example.py",
            "status": "modified",
            "patch": "@@ -1,2 +1,3 @@\n+def add(a, b):\n+    return a + b",
        }
    ]


def make_finding(start_line, end_line):
    return SimpleNamespace(
        start_line=start_line,
        end_line=end_line,
        severity="high",
        title="Test finding",
    )


@patch("app.services.review_pipeline.review_code")
@patch("app.services.review_pipeline.get_file_content")
@patch("app.services.review_pipeline.get_pull_request_files")
@patch("app.services.review_pipeline.get_pull_request")
def test_successful_review(
    mock_get_pr,
    mock_get_files,
    mock_get_content,
    mock_review_code,
    mock_pr,
    mock_files,
):
    mock_get_pr.return_value = mock_pr
    mock_get_files.return_value = mock_files
    mock_get_content.return_value = "def add(a, b):\n    return a + b"
    mock_review_code.return_value = SimpleNamespace(
        findings=[make_finding(1, 2)]
    )

    result = review_pull_request(3)

    assert result["pr_number"] == 3
    assert result["pr_title"] == "Test pull request"
    assert result["head_sha"] == "abc123"
    assert len(result["reviews"]) == 1
    assert result["reviews"][0]["filename"] == "app/example.py"
    mock_review_code.assert_called_once()


@patch("app.services.review_pipeline.get_pull_request_files")
@patch("app.services.review_pipeline.get_pull_request")
def test_ignore_non_python_files(
    mock_get_pr,
    mock_get_files,
    mock_pr,
):
    mock_get_pr.return_value = mock_pr
    mock_get_files.return_value = [
        {
            "filename": "README.md",
            "status": "modified",
            "patch": "@@ -1 +1 @@\n+Updated documentation",
        }
    ]

    result = review_pull_request(3)

    assert result["reviews"] == []


@patch("app.services.review_pipeline.get_pull_request_files")
@patch("app.services.review_pipeline.get_pull_request")
def test_ignore_removed_files(
    mock_get_pr,
    mock_get_files,
    mock_pr,
):
    mock_get_pr.return_value = mock_pr
    mock_get_files.return_value = [
        {
            "filename": "app/old.py",
            "status": "removed",
            "patch": "@@ -1 +0,0 @@\n-def old_function():",
        }
    ]

    result = review_pull_request(3)

    assert result["reviews"] == []


@patch("app.services.review_pipeline.get_pull_request_files")
@patch("app.services.review_pipeline.get_pull_request")
def test_ignore_files_without_patch(
    mock_get_pr,
    mock_get_files,
    mock_pr,
):
    mock_get_pr.return_value = mock_pr
    mock_get_files.return_value = [
        {
            "filename": "app/example.py",
            "status": "modified",
            "patch": None,
        }
    ]

    result = review_pull_request(3)

    assert result["reviews"] == []


@patch("app.services.review_pipeline.review_code")
@patch("app.services.review_pipeline.get_file_content")
@patch("app.services.review_pipeline.get_pull_request_files")
@patch("app.services.review_pipeline.get_pull_request")
def test_filter_findings_to_changed_lines(
    mock_get_pr,
    mock_get_files,
    mock_get_content,
    mock_review_code,
    mock_pr,
    mock_files,
):
    mock_get_pr.return_value = mock_pr
    mock_get_files.return_value = mock_files
    mock_get_content.return_value = "def add(a, b):\n    return a + b"

    mock_review_code.return_value = SimpleNamespace(
        findings=[
            make_finding(1, 2),
            make_finding(10, 12),
        ]
    )

    result = review_pull_request(3)

    findings = result["reviews"][0]["findings"]

    assert len(findings) == 1
    assert findings[0].start_line == 1


@patch("app.services.review_pipeline.get_file_content")
@patch("app.services.review_pipeline.get_pull_request_files")
@patch("app.services.review_pipeline.get_pull_request")
def test_raise_error_when_file_review_fails(
    mock_get_pr,
    mock_get_files,
    mock_get_content,
    mock_pr,
    mock_files,
):
    mock_get_pr.return_value = mock_pr
    mock_get_files.return_value = mock_files
    mock_get_content.side_effect = Exception("GitHub API unavailable")

    with pytest.raises(RuntimeError, match="Review incomplete"):
        review_pull_request(3)

@patch("app.services.review_pipeline.review_code")
@patch("app.services.review_pipeline.get_file_content")
@patch("app.services.review_pipeline.get_pull_request_files")
@patch("app.services.review_pipeline.get_pull_request")
def test_continue_reviewing_after_one_file_fails(
    mock_get_pr,
    mock_get_files,
    mock_get_content,
    mock_review_code,
    mock_pr,
    mock_files,
):
    mock_get_pr.return_value = mock_pr

    mock_get_files.return_value = mock_files + [
        {
            "filename": "app/second.py",
            "status": "modified",
            "patch": "@@ -1 +1 @@\n+def multiply(a, b):",
        }
    ]

    mock_get_content.side_effect = [
        Exception("GitHub API unavailable"),
        "def multiply(a, b):\n    return a * b",
    ]

    mock_review_code.return_value = SimpleNamespace(findings=[])

    with pytest.raises(RuntimeError, match="Review incomplete"):
        review_pull_request(3)

    assert mock_get_content.call_count == 2
    mock_review_code.assert_called_once()
