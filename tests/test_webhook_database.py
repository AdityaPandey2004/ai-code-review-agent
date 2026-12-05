
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sqlite3
import threading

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
    token = "worker-1"

    webhook.claim_review(
        "delivery-1", 3, "commit-abc",
        claim_token=token,
    )

    assert webhook.complete_review(
        "delivery-1", 3, "commit-abc", token
    ) is True

    result = webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    assert result == "delivery_completed"


def test_failed_review_can_be_retried(test_db):
    token = "worker-1"

    webhook.claim_review(
        "delivery-1", 3, "commit-abc",
        claim_token=token,
    )

    assert webhook.fail_review(
        "delivery-1", 3, "commit-abc", token
    ) is True

    result = webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    )

    assert result == "claimed"


def test_stale_processing_review_can_be_reclaimed(test_db):
    old_token = "old-worker"

    webhook.claim_review(
        "delivery-1", 3, "commit-abc",
        claim_token=old_token,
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

    new_token = "new-worker"

    result = webhook.claim_review(
        "delivery-1", 3, "commit-abc",
        claim_token=new_token,
    )

    assert result == "claimed"
    assert webhook.owns_claim(
        "delivery-1", 3, "commit-abc", new_token
    )


def test_old_worker_cannot_change_reclaimed_claim_status(test_db):
    old_token = "old-attempt"
    new_token = "new-attempt"

    assert webhook.claim_review(
        "delivery-1",
        3,
        "commit-abc",
        claim_token=old_token,
    ) == "claimed"

    # Simulate the old worker exceeding the stale timeout.
    with webhook.get_db() as connection:
        for table in ["webhook_events", "reviewed_commits"]:
            connection.execute(
                f"""
                UPDATE {table}
                SET updated_at = datetime('now', '-61 minutes')
                """
            )

    # A new worker reclaims the same delivery and commit.
    assert webhook.claim_review(
        "delivery-1",
        3,
        "commit-abc",
        claim_token=new_token,
    ) == "claimed"

    assert not webhook.owns_claim(
        "delivery-1", 3, "commit-abc", old_token
    )
    assert webhook.owns_claim(
        "delivery-1", 3, "commit-abc", new_token
    )

    # The old worker must not complete or fail the new worker's claim.
    assert webhook.complete_review(
        "delivery-1", 3, "commit-abc", old_token
    ) is False

    assert webhook.fail_review(
        "delivery-1", 3, "commit-abc", old_token
    ) is False

    # The new worker must still own the claim.
    assert webhook.owns_claim(
        "delivery-1", 3, "commit-abc", new_token
    )

    assert webhook.complete_review(
        "delivery-1", 3, "commit-abc", new_token
    ) is True

    assert not webhook.owns_claim(
        "delivery-1", 3, "commit-abc", new_token
    )

    assert webhook.claim_review(
        "delivery-1", 3, "commit-abc"
    ) == "delivery_completed"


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
    assert "repository" in event_columns
    assert "repository" in commit_columns
    assert "claim_token" in event_columns
    assert "claim_token" in commit_columns
    assert event_timestamp is not None
    assert commit_timestamp is not None

    assert (
        webhook.claim_review("new-delivery", 3, "old-commit")
        == "commit_completed"
    )


def test_reset_stale_processing_reviews_marks_processing_failed(test_db):
    processing_token = "processing-worker"
    completed_token = "completed-worker"

    webhook.claim_review(
        "delivery-processing",
        3,
        "commit-1",
        claim_token=processing_token,
    )

    webhook.claim_review(
        "delivery-completed",
        4,
        "commit-2",
        claim_token=completed_token,
    )

    assert webhook.complete_review(
        "delivery-completed",
        4,
        "commit-2",
        completed_token,
    ) is True

    # Make the processing review older than the 60-minute threshold.
    with webhook.get_db() as connection:
        for table in ["webhook_events", "reviewed_commits"]:
            connection.execute(
                f"""
                UPDATE {table}
                SET updated_at = datetime('now', '-61 minutes')
                WHERE status = 'processing'
                """
            )

    webhook.reset_stale_processing_reviews()

    assert webhook.claim_review(
        "delivery-processing", 3, "commit-1"
    ) == "claimed"

    assert webhook.claim_review(
        "delivery-completed", 4, "commit-2"
    ) == "delivery_completed"


def test_concurrent_claim_review_allows_only_one_winner(test_db):
    barrier = threading.Barrier(2)

    def attempt(delivery_id: str) -> str:
        barrier.wait()
        return webhook.claim_review(
            delivery_id,
            3,
            "shared-sha",
            repository="owner/repo",
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(attempt, ["delivery-a", "delivery-b"])
        )

    assert results.count("claimed") == 1
    assert any(
        result in {"commit_processing", "delivery_processing"}
        for result in results
    )


def test_new_commit_and_separate_repo_can_be_claimed(test_db):
    token = "worker-1"

    assert (
        webhook.claim_review(
            "del-1",
            3,
            "sha-1",
            repository="owner/repo-a",
            claim_token=token,
        )
        == "claimed"
    )

    assert webhook.complete_review(
        "del-1",
        3,
        "sha-1",
        token,
        repository="owner/repo-a",
    ) is True

    # New commit on the same PR and repo is reviewed normally.
    assert (
        webhook.claim_review(
            "del-2", 3, "sha-2",
            repository="owner/repo-a",
        )
        == "claimed"
    )

    # Same PR number and SHA in a different repository is isolated.
    assert (
        webhook.claim_review(
            "del-3", 3, "sha-1",
            repository="owner/repo-b",
        )
        == "claimed"
    )
