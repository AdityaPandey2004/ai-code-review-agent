
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.schemas.review import ReviewFinding
from app.services.github_pr import UnsupportedFileError
from app.services.review_pipeline import (
    build_review_source,
    review_pull_request,
)
from app.services.review_publisher import build_review_comments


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


def test_build_review_source_preserves_signature_and_docstring_for_unrelated_function():
    source = (
        "@cached\n"
        "def helper(x: int) -> int:\n"
        '    """Return doubled value."""\n'
        "    doubled = x * 2\n"
        "    return doubled\n"
        "\n"
        "\n"
        "def target(y: int) -> int:\n"
        "    return helper(y) + 1\n"
    )

    scoped = build_review_source(source, changed_lines=[9])

    assert "@cached" in scoped
    assert "def helper(x: int) -> int:" in scoped
    assert '"""Return doubled value."""' in scoped
    assert "doubled = x * 2" not in scoped
    assert "return doubled" not in scoped
    assert "...  # body omitted" in scoped
    assert scoped.splitlines()[7] == "def target(y: int) -> int:"
    assert scoped.splitlines()[8] == "    return helper(y) + 1"


def test_build_review_source_handles_async_decorators_and_nested_functions():
    source = (
        "@trace\n"
        "async def unrelated(n: int) -> int:\n"
        "    temp = n + 1\n"
        "    return temp\n"
        "\n"
        "@router.get('/items')\n"
        "async def changed_endpoint(x: int) -> int:\n"
        "    def inner(v: int) -> int:\n"
        "        return v * 2\n"
        "    return inner(x)\n"
    )

    # Change on nested function body (line 9) and decorator (line 6)
    scoped_nested = build_review_source(source, changed_lines=[9])
    assert "async def unrelated(n: int) -> int:" in scoped_nested
    assert "temp = n + 1" not in scoped_nested
    assert "def inner(v: int) -> int:" in scoped_nested
    assert "return v * 2" in scoped_nested
    assert scoped_nested.splitlines()[6] == "async def changed_endpoint(x: int) -> int:"

    scoped_decorator = build_review_source(source, changed_lines=[6])
    assert "@router.get('/items')" in scoped_decorator
    assert "return inner(x)" in scoped_decorator


def test_build_review_source_fallbacks():
    class_source = (
        "class Service:\n"
        "    def run(self, x: int) -> int:\n"
        "        return x + 1\n"
    )
    assert build_review_source(class_source, changed_lines=[3]) == class_source

    module_source = "RATE = 0.2\n\ndef calc(x: float) -> float:\n    return x * RATE\n"
    assert build_review_source(module_source, changed_lines=[1]) == module_source

    invalid_source = "def broken(:\n    pass\n"
    assert build_review_source(invalid_source, changed_lines=[1]) == invalid_source


@patch("app.services.review_pipeline.review_code")
@patch("app.services.review_pipeline.get_file_content")
@patch("app.services.review_pipeline.get_pull_request_files")
@patch("app.services.review_pipeline.get_pull_request")
def test_review_pull_request_uses_single_head_sha_for_all_files(
    mock_get_pr,
    mock_get_files,
    mock_get_content,
    mock_review_code,
):
    mock_get_pr.return_value = {
        "head": {"sha": "commit-sha-1"},
        "title": "Consistent commit test",
    }
    mock_get_files.return_value = [
        {
            "filename": "app/first.py",
            "status": "modified",
            "patch": "@@ -1 +1 @@\n+x = 1",
        },
        {
            "filename": "app/second.py",
            "status": "modified",
            "patch": "@@ -1 +1 @@\n+y = 2",
        },
    ]
    mock_get_content.side_effect = ["x = 1\n", "y = 2\n"]
    mock_review_code.return_value = SimpleNamespace(findings=[])

    result = review_pull_request(7)

    assert result["head_sha"] == "commit-sha-1"
    mock_get_pr.assert_called_once_with(7)
    assert mock_get_content.call_args_list == [
        ((7, "app/first.py"), {"ref": "commit-sha-1"}),
        ((7, "app/second.py"), {"ref": "commit-sha-1"}),
    ]


@patch("app.services.review_pipeline.review_code")
@patch("app.services.review_pipeline.get_file_content")
@patch("app.services.review_pipeline.get_pull_request_files")
@patch("app.services.review_pipeline.get_pull_request")
def test_review_pull_request_filters_confidence_and_publishes_original_line(
    mock_get_pr,
    mock_get_files,
    mock_get_content,
    mock_review_code,
    mock_pr,
):
    source = (
        "def helper(a: int) -> int:\n"
        '    """Add ten."""\n'
        "    step1 = a + 5\n"
        "    step2 = step1 + 5\n"
        "    step3 = step2\n"
        "    return step3\n"
        "\n"
        "def apply_discount(price: float, pct: float) -> float:\n"
        "    return price * pct / 100\n"
    )
    mock_get_pr.return_value = mock_pr
    mock_get_files.return_value = [
        {
            "filename": "app/pricing.py",
            "status": "modified",
            "patch": "@@ -8,2 +8,2 @@\n def apply_discount(price: float, pct: float) -> float:\n+    return price * pct / 100",
        }
    ]
    mock_get_content.return_value = source

    low_conf = ReviewFinding(
        category="bug",
        severity="medium",
        title="Uncertain guess",
        description="Might be wrong under some conditions.",
        suggested_fix="return price",
        confidence=0.79,
        start_line=9,
        end_line=9,
    )
    at_threshold = ReviewFinding(
        category="bug",
        severity="high",
        title="Returns discount instead of discounted price",
        description="apply_discount returns the discount amount instead of final price.",
        suggested_fix="return price * (1 - pct / 100)",
        confidence=0.80,
        start_line=9,
        end_line=9,
    )
    mock_review_code.return_value = SimpleNamespace(
        findings=[low_conf, at_threshold]
    )

    result = review_pull_request(3)
    findings = result["reviews"][0]["findings"]
    assert len(findings) == 1
    assert findings[0].title == "Returns discount instead of discounted price"

    comments = build_review_comments(result)
    assert len(comments) == 1
    assert comments[0]["line"] == 9
    assert comments[0]["side"] == "RIGHT"


@patch("app.services.review_pipeline.review_code")
@patch("app.services.review_pipeline.get_file_content")
@patch("app.services.review_pipeline.get_pull_request_files")
@patch("app.services.review_pipeline.get_pull_request")
def test_review_pull_request_skips_superseded_commit(
    mock_get_pr,
    mock_get_files,
    mock_get_content,
    mock_review_code,
):
    mock_get_pr.return_value = {
        "head": {"sha": "newer-sha"},
        "title": "Superseded PR",
    }

    result = review_pull_request(3, expected_head_sha="older-sha")

    assert result["superseded"] is True
    assert result["reviews"] == []
    mock_get_files.assert_not_called()
    mock_get_content.assert_not_called()
    mock_review_code.assert_not_called()


@patch("app.services.review_pipeline.review_code")
@patch("app.services.review_pipeline.get_file_content")
@patch("app.services.review_pipeline.get_pull_request_files")
@patch("app.services.review_pipeline.get_pull_request")
def test_review_pull_request_skips_unsupported_file_without_failing_pr(
    mock_get_pr,
    mock_get_files,
    mock_get_content,
    mock_review_code,
    mock_pr,
):
    mock_get_pr.return_value = mock_pr
    mock_get_files.return_value = [
        {
            "filename": "app/large_generated.py",
            "status": "modified",
            "patch": "@@ -1 +1 @@\n+x = 1",
        },
        {
            "filename": "app/normal.py",
            "status": "modified",
            "patch": "@@ -1 +1 @@\n+def ok():\n+    return 1",
        },
    ]
    mock_get_content.side_effect = [
        UnsupportedFileError("Unsupported or missing file content"),
        "def ok():\n    return 1\n",
    ]
    mock_review_code.return_value = SimpleNamespace(findings=[])

    result = review_pull_request(3)

    assert len(result["reviews"]) == 1
    assert result["reviews"][0]["filename"] == "app/normal.py"
    mock_review_code.assert_called_once()
