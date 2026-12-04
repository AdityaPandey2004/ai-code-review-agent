
from contextlib import closing
import sqlite3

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
            SET updated_at = datetime('now', '-61 minutes')
            WHERE delivery_id = ?
        """, ("delivery-1",))

        connection.execute("""
            UPDATE reviewed_commits
            SET updated_at = datetime('now', '-61 minutes')
            WHERE pr_number = ? AND head_sha = ?
        """, (3, "commit-abc"))

    result = webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    assert result == "claimed"


def test_migrate_old_database_schema(tmp_path, monkeypatch):
    old_db_path = tmp_path / "old_webhook.db"

    # Create database tables using the old schema.
    with closing(sqlite3.connect(old_db_path)) as connection:
        with connection:
            connection.execute("""
                CREATE TABLE webhook_events (
                    delivery_id TEXT PRIMARY KEY,
                    pr_number INTEGER NOT NULL,
                    head_sha TEXT NOT NULL,
                    status TEXT NOT NULL
                )
            """)

            connection.execute("""
                CREATE TABLE reviewed_commits (
                    pr_number INTEGER NOT NULL,
                    head_sha TEXT NOT NULL,
                    status TEXT NOT NULL,
                    PRIMARY KEY (pr_number, head_sha)
                )
            """)

            connection.execute("""
                INSERT INTO webhook_events
                (delivery_id, pr_number, head_sha, status)
                VALUES ('old-delivery', 3, 'old-commit', 'completed')
            """)

            connection.execute("""
                INSERT INTO reviewed_commits
                (pr_number, head_sha, status)
                VALUES (3, 'old-commit', 'completed')
            """)

    monkeypatch.setattr(webhook, "DB_PATH", old_db_path)

    # Run the migration.
    webhook.initialize_database()

    with closing(sqlite3.connect(old_db_path)) as connection:
        event_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(webhook_events)"
            )
        }

        commit_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(reviewed_commits)"
            )
        }

        event_timestamp = connection.execute(
            "SELECT updated_at FROM webhook_events"
        ).fetchone()[0]

        commit_timestamp = connection.execute(
            "SELECT updated_at FROM reviewed_commits"
        ).fetchone()[0]

    assert "updated_at" in event_columns
    assert "updated_at" in commit_columns
    assert event_timestamp is not None
    assert commit_timestamp is not None
