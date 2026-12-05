
from unittest.mock import Mock

import app.webhook as webhook


CLAIM_TOKEN = "test-worker-token"


def mock_ownership(monkeypatch, owns=True):
    mock_owns = Mock(return_value=owns)
    monkeypatch.setattr(webhook, "owns_claim", mock_owns)
    return mock_owns


def test_successful_review_with_comments(monkeypatch):
    result = {"head_sha": "abc123"}
    comments = [{"path": "app/example.py", "line": 2}]

    monkeypatch.setattr(
        webhook, "review_pull_request", Mock(return_value=result)
    )
    monkeypatch.setattr(
        webhook, "build_review_comments", Mock(return_value=comments)
    )
    mock_post = Mock(return_value={"html_url": "https://github.com/test"})
    monkeypatch.setattr(webhook, "post_pull_request_review", mock_post)

    mock_ownership(monkeypatch)

    mock_complete = Mock()
    monkeypatch.setattr(webhook, "complete_review", mock_complete)

    mock_fail = Mock()
    monkeypatch.setattr(webhook, "fail_review", mock_fail)

    webhook.process_pull_request_review(
        3, "delivery-1", (3, "abc123"), CLAIM_TOKEN
    )

    mock_post.assert_called_once_with(
        pr_number=3,
        commit_id="abc123",
        comments=comments,
    )
    mock_complete.assert_called_once_with(
        "delivery-1", 3, "abc123", CLAIM_TOKEN
    )
    mock_fail.assert_not_called()


def test_successful_review_without_comments(monkeypatch):
    monkeypatch.setattr(
        webhook, "review_pull_request",
        Mock(return_value={"head_sha": "abc123"}),
    )
    monkeypatch.setattr(
        webhook, "build_review_comments", Mock(return_value=[])
    )

    mock_post = Mock()
    monkeypatch.setattr(webhook, "post_pull_request_review", mock_post)

    mock_ownership(monkeypatch)

    mock_complete = Mock()
    monkeypatch.setattr(webhook, "complete_review", mock_complete)

    webhook.process_pull_request_review(
        3, "delivery-2", (3, "abc123"), CLAIM_TOKEN
    )

    mock_post.assert_not_called()
    mock_complete.assert_called_once_with(
        "delivery-2", 3, "abc123", CLAIM_TOKEN
    )


def test_failed_review_marks_database_failed(monkeypatch):
    monkeypatch.setattr(
        webhook, "review_pull_request",
        Mock(side_effect=RuntimeError("Review failed")),
    )

    mock_fail = Mock()
    monkeypatch.setattr(webhook, "fail_review", mock_fail)

    mock_complete = Mock()
    monkeypatch.setattr(webhook, "complete_review", mock_complete)

    webhook.process_pull_request_review(
        3, "delivery-3", (3, "abc123"), CLAIM_TOKEN
    )

    mock_fail.assert_called_once_with(
        "delivery-3", 3, "abc123", CLAIM_TOKEN
    )
    mock_complete.assert_not_called()


def test_database_failure_while_marking_review_failed(monkeypatch):
    monkeypatch.setattr(
        webhook, "review_pull_request",
        Mock(side_effect=RuntimeError("Review failed")),
    )

    mock_fail = Mock(
        side_effect=RuntimeError("Database unavailable")
    )
    monkeypatch.setattr(webhook, "fail_review", mock_fail)

    mock_complete = Mock()
    monkeypatch.setattr(webhook, "complete_review", mock_complete)

    # The database failure must not escape the background task.
    webhook.process_pull_request_review(
        3, "delivery-4", (3, "abc123"), CLAIM_TOKEN
    )

    mock_fail.assert_called_once_with(
        "delivery-4", 3, "abc123", CLAIM_TOKEN
    )
    mock_complete.assert_not_called()


def test_complete_review_failure_after_post_does_not_mark_failed(monkeypatch):
    monkeypatch.setattr(
        webhook,
        "review_pull_request",
        Mock(return_value={"head_sha": "abc123"}),
    )
    monkeypatch.setattr(
        webhook,
        "build_review_comments",
        Mock(return_value=[{"path": "app/example.py", "line": 2}]),
    )
    monkeypatch.setattr(
        webhook,
        "post_pull_request_review",
        Mock(return_value={"html_url": "https://github.com/test"}),
    )

    mock_ownership(monkeypatch)

    mock_complete = Mock(side_effect=RuntimeError("SQLite busy"))
    monkeypatch.setattr(webhook, "complete_review", mock_complete)

    mock_fail = Mock()
    monkeypatch.setattr(webhook, "fail_review", mock_fail)

    webhook.process_pull_request_review(
        3, "delivery-5", (3, "abc123"), CLAIM_TOKEN
    )

    mock_complete.assert_called_once_with(
        "delivery-5", 3, "abc123", CLAIM_TOKEN
    )
    mock_fail.assert_not_called()


def test_failed_github_publication_marks_database_failed(monkeypatch):
    monkeypatch.setattr(
        webhook,
        "review_pull_request",
        Mock(return_value={"head_sha": "abc123"}),
    )
    monkeypatch.setattr(
        webhook,
        "build_review_comments",
        Mock(return_value=[{"path": "app/example.py", "line": 2}]),
    )
    monkeypatch.setattr(
        webhook,
        "post_pull_request_review",
        Mock(side_effect=RuntimeError("GitHub 422")),
    )

    mock_ownership(monkeypatch)

    mock_complete = Mock()
    mock_fail = Mock()
    monkeypatch.setattr(webhook, "complete_review", mock_complete)
    monkeypatch.setattr(webhook, "fail_review", mock_fail)

    webhook.process_pull_request_review(
        3, "delivery-6", (3, "abc123"), CLAIM_TOKEN
    )

    mock_complete.assert_not_called()
    mock_fail.assert_called_once_with(
        "delivery-6", 3, "abc123", CLAIM_TOKEN
    )


def test_lost_claim_ownership_skips_publication_and_status_updates(
    monkeypatch,
):
    monkeypatch.setattr(
        webhook,
        "review_pull_request",
        Mock(return_value={"head_sha": "abc123"}),
    )
    monkeypatch.setattr(
        webhook,
        "build_review_comments",
        Mock(return_value=[{"path": "app/example.py", "line": 2}]),
    )

    mock_ownership(monkeypatch, owns=False)

    mock_post = Mock()
    mock_complete = Mock()
    mock_fail = Mock()

    monkeypatch.setattr(webhook, "post_pull_request_review", mock_post)
    monkeypatch.setattr(webhook, "complete_review", mock_complete)
    monkeypatch.setattr(webhook, "fail_review", mock_fail)

    webhook.process_pull_request_review(
        3, "delivery-7", (3, "abc123"), CLAIM_TOKEN
    )

    mock_post.assert_not_called()
    mock_complete.assert_not_called()
    mock_fail.assert_not_called()
