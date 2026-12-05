
import hashlib
import hmac
import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

import app.webhook as webhook


EXPECTED_REPOSITORY = "AdityaPandey2004/ai-code-review-agent"


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Give every test its own temporary SQLite database.
    monkeypatch.setattr(
        webhook,
        "DB_PATH",
        tmp_path / "test_webhook.db",
    )

    monkeypatch.setattr(
        webhook,
        "WEBHOOK_SECRET",
        "test-secret",
    )

    monkeypatch.setattr(
        webhook,
        "GITHUB_REPOSITORY",
        EXPECTED_REPOSITORY,
    )

    webhook.initialize_database()

    return TestClient(webhook.app)


def make_payload(
    action="opened",
    pr_number=3,
    head_sha="abc123",
    repository_full_name=EXPECTED_REPOSITORY,
):
    return {
        "action": action,
        "repository": {
            "full_name": repository_full_name,
        },
        "pull_request": {
            "number": pr_number,
            "head": {"sha": head_sha},
        },
    }


def make_signature(payload):
    signature = hmac.new(
        b"test-secret",
        payload,
        hashlib.sha256,
    ).hexdigest()

    return f"sha256={signature}"


def send_webhook(
    client,
    payload,
    delivery_id="delivery-123",
    event="pull_request",
    signature=None,
):
    body = json.dumps(payload).encode("utf-8")

    headers = {
        "X-GitHub-Event": event,
        "X-GitHub-Delivery": delivery_id,
        "X-Hub-Signature-256": signature or make_signature(body),
    }

    return client.post(
        "/webhook",
        content=body,
        headers=headers,
    )


def send_raw_webhook(client, body, delivery_id="delivery-raw"):
    headers = {
        "X-GitHub-Event": "pull_request",
        "X-GitHub-Delivery": delivery_id,
        "X-Hub-Signature-256": make_signature(body),
    }

    return client.post(
        "/webhook",
        content=body,
        headers=headers,
    )


def get_claim_token(delivery_id):
    with webhook.get_db() as connection:
        row = connection.execute(
            """
            SELECT claim_token
            FROM webhook_events
            WHERE delivery_id = ?
            """,
            (delivery_id,),
        ).fetchone()

    return row["claim_token"]


def test_reject_invalid_signature(client):
    payload = make_payload()

    response = send_webhook(
        client,
        payload,
        signature="sha256=invalid",
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid webhook signature"


def test_ignore_non_pull_request_event(client):
    payload = make_payload()

    response = send_webhook(
        client,
        payload,
        event="push",
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Event ignored"


def test_reject_missing_delivery_id(client):
    payload = make_payload()
    body = json.dumps(payload).encode("utf-8")

    response = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": make_signature(body),
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Missing GitHub delivery ID"


def test_ignore_unsupported_pull_request_action(client):
    payload = make_payload(action="closed")

    response = send_webhook(client, payload)

    assert response.status_code == 200
    assert response.json()["message"] == "Pull request action ignored"


def test_accept_valid_pull_request(client, monkeypatch):
    mock_process = Mock()

    monkeypatch.setattr(
        webhook,
        "process_pull_request_review",
        mock_process,
    )

    payload = make_payload()

    response = send_webhook(client, payload)

    assert response.status_code == 200
    assert response.json()["message"] == "Pull request review queued"
    assert response.json()["pr_number"] == 3

    mock_process.assert_called_once()

    args = mock_process.call_args.args

    assert args[:3] == (
        3,
        "delivery-123",
        (3, "abc123"),
    )
    assert isinstance(args[3], str)
    assert args[3]


def test_reject_unapproved_repository(client, monkeypatch):
    mock_process = Mock()

    monkeypatch.setattr(
        webhook,
        "process_pull_request_review",
        mock_process,
    )

    payload = make_payload(
        repository_full_name="someone-else/another-repository",
    )

    response = send_webhook(client, payload)

    assert response.status_code == 403
    assert response.json()["detail"] == "Repository is not authorized"

    mock_process.assert_not_called()


def test_accept_repository_name_case_insensitively(client, monkeypatch):
    monkeypatch.setattr(
        webhook,
        "process_pull_request_review",
        Mock(),
    )

    payload = make_payload(
        repository_full_name="adityapandey2004/AI-CODE-REVIEW-AGENT",
    )

    response = send_webhook(client, payload)

    assert response.status_code == 200
    assert response.json()["message"] == "Pull request review queued"


def test_reject_missing_repository_data(client):
    payload = make_payload()
    del payload["repository"]

    response = send_webhook(client, payload)

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid repository data"


def test_reject_invalid_repository_structure(client):
    payload = make_payload()
    payload["repository"] = {
        "full_name": 123,
    }

    response = send_webhook(client, payload)

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid repository data"


def test_reject_malformed_repository_name(client):
    payload = make_payload(
        repository_full_name="AdityaPandey2004//ai-code-review-agent",
    )

    response = send_webhook(client, payload)

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid repository data"


def test_reject_missing_repository_configuration(client, monkeypatch):
    monkeypatch.setattr(
        webhook,
        "GITHUB_REPOSITORY",
        None,
    )

    response = send_webhook(client, make_payload())

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Repository allowlist is not configured"
    )


def test_reject_duplicate_processing_delivery(client, monkeypatch):
    monkeypatch.setattr(
        webhook,
        "process_pull_request_review",
        Mock(),
    )

    payload = make_payload()

    first_response = send_webhook(client, payload)
    second_response = send_webhook(client, payload)

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert second_response.json()["message"] == (
        "Delivery already being processed"
    )


def test_reject_completed_delivery(client, monkeypatch):
    monkeypatch.setattr(
        webhook,
        "process_pull_request_review",
        Mock(),
    )

    payload = make_payload()

    send_webhook(client, payload)

    webhook.complete_review(
        "delivery-123",
        3,
        "abc123",
        get_claim_token("delivery-123"),
    )

    response = send_webhook(client, payload)

    assert response.status_code == 200
    assert response.json()["message"] == "Delivery already completed"


def test_reject_already_reviewed_commit(client, monkeypatch):
    monkeypatch.setattr(
        webhook,
        "process_pull_request_review",
        Mock(),
    )

    first_payload = make_payload()

    send_webhook(
        client,
        first_payload,
        delivery_id="delivery-123",
    )

    webhook.complete_review(
        "delivery-123",
        3,
        "abc123",
        get_claim_token("delivery-123"),
    )

    second_response = send_webhook(
        client,
        first_payload,
        delivery_id="delivery-456",
    )

    assert second_response.status_code == 200
    assert second_response.json()["message"] == (
        "This commit has already been reviewed"
    )


def test_reject_malformed_json(client):
    response = send_raw_webhook(
        client,
        b'{"action":',
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid JSON payload"


def test_reject_non_object_json(client):
    body = json.dumps(["opened"]).encode("utf-8")

    response = send_raw_webhook(client, body)

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid webhook payload"


def test_reject_missing_pull_request_data(client):
    payload = {
        "action": "opened",
        "repository": {
            "full_name": EXPECTED_REPOSITORY,
        },
    }

    response = send_webhook(client, payload)

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid pull request data"


def test_reject_invalid_pull_request_structure(client):
    payload = make_payload()
    payload["pull_request"]["head"] = []

    response = send_webhook(client, payload)

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid pull request data"


def test_reject_oversized_webhook_payload(client):
    max_body_size = 25 * 1024 * 1024
    payload = b"x" * (max_body_size + 1)

    response = client.post(
        "/webhook",
        content=payload,
    )

    assert response.status_code == 413


def test_health_check(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "status": "AI Code Review Agent is running"
    }


def test_synchronize_with_new_commit_after_completed_review_is_queued(
    client, monkeypatch
):
    mock_process = Mock()
    monkeypatch.setattr(webhook, "process_pull_request_review", mock_process)

    first_payload = make_payload(action="opened", head_sha="sha-1")
    first_resp = send_webhook(client, first_payload, delivery_id="del-1")
    assert first_resp.status_code == 200
    assert first_resp.json()["message"] == "Pull request review queued"

    webhook.complete_review(
        "del-1",
        3,
        "sha-1",
        get_claim_token("del-1"),
        repository=EXPECTED_REPOSITORY,
    )

    second_payload = make_payload(action="synchronize", head_sha="sha-2")
    second_resp = send_webhook(client, second_payload, delivery_id="del-2")
    assert second_resp.status_code == 200
    assert second_resp.json()["message"] == "Pull request review queued"
    assert mock_process.call_count == 2


def test_synchronize_with_same_commit_is_rejected_after_completion(
    client, monkeypatch
):
    mock_process = Mock()
    monkeypatch.setattr(webhook, "process_pull_request_review", mock_process)

    first_payload = make_payload(action="synchronize", head_sha="sha-1")
    send_webhook(client, first_payload, delivery_id="del-1")

    webhook.complete_review(
        "del-1",
        3,
        "sha-1",
        get_claim_token("del-1"),
        repository=EXPECTED_REPOSITORY,
    )

    second_payload = make_payload(action="synchronize", head_sha="sha-1")
    second_resp = send_webhook(client, second_payload, delivery_id="del-2")
    assert second_resp.status_code == 200
    assert second_resp.json()["message"] == "This commit has already been reviewed"
    assert mock_process.call_count == 1
