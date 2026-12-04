
import pytest

import app.webhook as webhook


@pytest.fixture
def test_db(tmp_path, monkeypatch):
    monkeypatch.setattr(
        webhook,
        "DB_PATH",
        tmp_path / "test_webhook.db",
    )

    webhook.initialize_database()


def test_claim_new_review(test_db):
    result = webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    assert result == "claimed"


def test_reject_duplicate_processing_review(test_db):
    first = webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    second = webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    assert first == "claimed"
    assert second == "delivery_processing"


def test_completed_review_cannot_be_claimed_again(test_db):
    webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    webhook.complete_review(
        "delivery-1", 3, "commit-abc"
    )

    result = webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    assert result == "delivery_completed"


def test_failed_review_can_be_retried(test_db):
    webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    webhook.fail_review(
        "delivery-1", 3, "commit-abc"
    )

    result = webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    assert result == "claimed"


def test_stale_processing_review_can_be_reclaimed(test_db):
    webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    with webhook.get_db() as connection:
        connection.execute("""
            UPDATE webhook_events
            SET updated_at = datetime('now', '-31 minutes')
            WHERE delivery_id = ?
        """, ("delivery-1",))

        connection.execute("""
            UPDATE reviewed_commits
            SET updated_at = datetime('now', '-31 minutes')
            WHERE pr_number = ? AND head_sha = ?
        """, (3, "commit-abc"))

    result = webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    assert result == "claimed"
