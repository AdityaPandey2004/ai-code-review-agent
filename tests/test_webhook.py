
import hashlib
import hmac
import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

import app.webhook as webhook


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

    webhook.initialize_database()

    return TestClient(webhook.app)


def make_payload(action="opened", pr_number=3, head_sha="abc123"):
    return {
        "action": action,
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


def send_webhook(client, payload, delivery_id="delivery-123",
                 event="pull_request", signature=None):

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

    mock_process.assert_called_once_with(
        3,
        "delivery-123",
        (3, "abc123"),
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
    payload = {"action": "opened"}
    body = json.dumps(payload).encode("utf-8")

    response = send_raw_webhook(client, body)

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid pull request data"


def test_reject_invalid_pull_request_structure(client):
    payload = {
        "action": "opened",
        "pull_request": {
            "number": 3,
            "head": [],
        },
    }
    body = json.dumps(payload).encode("utf-8")

    response = send_raw_webhook(client, body)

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
