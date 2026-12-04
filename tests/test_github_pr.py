
from unittest.mock import Mock

import app.services.github_pr as github_pr


def mock_response(json_data):
    response = Mock()
    response.json.return_value = json_data
    response.raise_for_status.return_value = None
    return response


def test_get_headers(monkeypatch):
    monkeypatch.setattr(
        github_pr,
        "get_installation_token",
        lambda: "test-token",
    )

    headers = github_pr.get_headers()

    assert headers["Authorization"] == "Bearer test-token"
    assert headers["Accept"] == "application/vnd.github+json"
    assert headers["X-GitHub-Api-Version"] == "2022-11-28"


def test_get_pull_request(monkeypatch):
    expected = {"number": 3, "title": "Test PR"}
    response = mock_response(expected)

    mock_get = Mock(return_value=response)
    monkeypatch.setattr(github_pr.httpx, "get", mock_get)
    monkeypatch.setattr(github_pr, "get_headers", lambda: {"Authorization": "test"})

    result = github_pr.get_pull_request(3)

    assert result == expected
    mock_get.assert_called_once_with(
        "https://api.github.com/repos/AdityaPandey2004/ai-code-review-agent/pulls/3",
        headers={"Authorization": "test"},
        timeout=20,
    )


def test_get_pull_request_files(monkeypatch):
    expected = [{"filename": "app/main.py"}]
    response = mock_response(expected)

    mock_get = Mock(return_value=response)
    monkeypatch.setattr(github_pr.httpx, "get", mock_get)
    monkeypatch.setattr(github_pr, "get_headers", lambda: {"Authorization": "test"})

    result = github_pr.get_pull_request_files(3)

    assert result == expected
    mock_get.assert_called_once_with(
        "https://api.github.com/repos/AdityaPandey2004/ai-code-review-agent/pulls/3/files",
        headers={"Authorization": "test"},
        timeout=20,
    )


def test_get_file_content(monkeypatch):
    import base64

    expected_content = "def hello():\n    return 'world'"
    encoded_content = base64.b64encode(
        expected_content.encode("utf-8")
    ).decode("utf-8")

    monkeypatch.setattr(
        github_pr,
        "get_pull_request",
        lambda pr_number: {"head": {"sha": "abc123"}},
    )
    monkeypatch.setattr(
        github_pr,
        "get_headers",
        lambda: {"Authorization": "test"},
    )

    response = mock_response({"content": encoded_content})
    mock_get = Mock(return_value=response)

    monkeypatch.setattr(github_pr.httpx, "get", mock_get)

    result = github_pr.get_file_content(
        3,
        "app/my file.py",
    )

    assert result == expected_content

    mock_get.assert_called_once_with(
        "https://api.github.com/repos/AdityaPandey2004/ai-code-review-agent/contents/app/my%20file.py",
        headers={"Authorization": "test"},
        params={"ref": "abc123"},
        timeout=20,
    )


def test_post_pull_request_review(monkeypatch):
    expected = {"id": 123, "state": "commented"}
    response = mock_response(expected)

    mock_post = Mock(return_value=response)
    monkeypatch.setattr(github_pr.httpx, "post", mock_post)
    monkeypatch.setattr(github_pr, "get_headers", lambda: {"Authorization": "test"})

    comments = [{"path": "app/main.py", "line": 2, "body": "Possible bug"}]

    result = github_pr.post_pull_request_review(
        3,
        "abc123",
        comments,
    )

    assert result == expected

    mock_post.assert_called_once_with(
        "https://api.github.com/repos/AdityaPandey2004/ai-code-review-agent/pulls/3/reviews",
        headers={"Authorization": "test"},
        json={
            "commit_id": "abc123",
            "event": "COMMENT",
            "comments": comments,
        },
        timeout=30,
    )
