
from unittest.mock import Mock

import pytest

import app.services.github_pr as github_pr


@pytest.fixture(autouse=True)
def configure_repository(monkeypatch):
    monkeypatch.setenv(
        "GITHUB_REPOSITORY",
        "AdityaPandey2004/ai-code-review-agent",
    )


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


def test_get_pull_request_files_pagination(monkeypatch):
    first_page = [
        {"filename": f"app/file_{i}.py"}
        for i in range(100)
    ]
    second_page = [{"filename": "app/last_file.py"}]

    responses = [
        mock_response(first_page),
        mock_response(second_page),
    ]

    mock_get = Mock(side_effect=responses)

    monkeypatch.setattr(github_pr.httpx, "get", mock_get)
    monkeypatch.setattr(
        github_pr,
        "get_headers",
        lambda: {"Authorization": "test"},
    )

    result = github_pr.get_pull_request_files(3)

    assert len(result) == 101
    assert result[-1]["filename"] == "app/last_file.py"
    assert mock_get.call_count == 2

    assert mock_get.call_args_list[0].kwargs["params"] == {
        "per_page": 100,
        "page": 1,
    }

    assert mock_get.call_args_list[1].kwargs["params"] == {
        "per_page": 100,
        "page": 2,
    }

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


def test_get_file_content_uses_explicit_ref_without_fetching_pr(monkeypatch):
    import base64

    encoded_content = base64.b64encode(b"x = 1\n").decode("utf-8")
    mock_get_pr = Mock()
    monkeypatch.setattr(github_pr, "get_pull_request", mock_get_pr)
    monkeypatch.setattr(
        github_pr,
        "get_headers",
        lambda: {"Authorization": "test"},
    )

    mock_get = Mock(return_value=mock_response({"content": encoded_content}))
    monkeypatch.setattr(github_pr.httpx, "get", mock_get)

    content = github_pr.get_file_content(
        3,
        "app/example.py",
        ref="pinned-sha",
    )

    assert content == "x = 1\n"
    mock_get_pr.assert_not_called()
    assert mock_get.call_args.kwargs["params"] == {"ref": "pinned-sha"}


def test_github_pr_uses_configured_github_repository(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "octocat/hello-world")
    monkeypatch.setattr(
        github_pr,
        "get_headers",
        lambda: {"Authorization": "test"},
    )

    mock_get = Mock(return_value=mock_response({"number": 5}))
    monkeypatch.setattr(github_pr.httpx, "get", mock_get)

    github_pr.get_pull_request(5)

    assert (
        mock_get.call_args.args[0]
        == "https://api.github.com/repos/octocat/hello-world/pulls/5"
    )


@pytest.mark.parametrize("bad_repo", ["", "invalid-format", "owner/"])
def test_github_pr_rejects_invalid_repository_config(monkeypatch, bad_repo):
    monkeypatch.setenv("GITHUB_REPOSITORY", bad_repo)

    with pytest.raises(RuntimeError, match="GITHUB_REPOSITORY"):
        github_pr.get_pull_request(1)


def test_get_file_content_rejects_unsupported_encoding(monkeypatch):
    monkeypatch.setattr(
        github_pr,
        "get_headers",
        lambda: {"Authorization": "test"},
    )
    mock_get = Mock(
        return_value=mock_response({"encoding": "none", "size": 2_000_000})
    )
    monkeypatch.setattr(github_pr.httpx, "get", mock_get)

    with pytest.raises(ValueError, match="Unsupported or missing file content"):
        github_pr.get_file_content(3, "app/large.py", ref="abc123")


def test_get_file_content_rejects_non_utf8_bytes(monkeypatch):
    import base64

    monkeypatch.setattr(
        github_pr,
        "get_headers",
        lambda: {"Authorization": "test"},
    )
    encoded_binary = base64.b64encode(b"\xff\xfe\x00\x01").decode("utf-8")
    mock_get = Mock(return_value=mock_response({"content": encoded_binary}))
    monkeypatch.setattr(github_pr.httpx, "get", mock_get)

    with pytest.raises(ValueError, match="not valid UTF-8"):
        github_pr.get_file_content(3, "app/binary.py", ref="abc123")


def test_post_pull_request_review_logs_and_raises_on_422(monkeypatch, capsys):
    import httpx

    monkeypatch.setattr(
        github_pr,
        "get_headers",
        lambda: {"Authorization": "test"},
    )
    request = httpx.Request(
        "POST",
        "https://api.github.com/repos/AdityaPandey2004/ai-code-review-agent/pulls/3/reviews",
    )
    response = httpx.Response(
        422,
        text='{"message":"Validation Failed"}',
        request=request,
    )
    monkeypatch.setattr(github_pr.httpx, "post", Mock(return_value=response))

    with pytest.raises(httpx.HTTPStatusError):
        github_pr.post_pull_request_review(3, "abc123", [])

    captured = capsys.readouterr()
    assert "422" in captured.out
    assert "Validation Failed" in captured.out


def test_get_file_content_rejects_files_over_reported_size_limit(monkeypatch):
    monkeypatch.setattr(
        github_pr,
        "get_headers",
        lambda: {"Authorization": "test"},
    )

    mock_get = Mock(
        return_value=mock_response({
            "encoding": "base64",
            "content": "eCA9IDEK",
            "size": 1_000_001,
        })
    )
    monkeypatch.setattr(github_pr.httpx, "get", mock_get)

    with pytest.raises(ValueError, match="exceeds the 1 MB review limit"):
        github_pr.get_file_content(3, "app/large.py", ref="abc123")


def test_get_file_content_rejects_files_over_decoded_size_limit(monkeypatch):
    import base64

    monkeypatch.setattr(
        github_pr,
        "get_headers",
        lambda: {"Authorization": "test"},
    )

    large_content = "x" * 1_000_001
    encoded_content = base64.b64encode(
        large_content.encode("utf-8")
    ).decode("utf-8")

    mock_get = Mock(
        return_value=mock_response({
            "encoding": "base64",
            "content": encoded_content,
            "size": 0,
        })
    )
    monkeypatch.setattr(github_pr.httpx, "get", mock_get)

    with pytest.raises(ValueError, match="Decoded file exceeds the 1 MB"):
        github_pr.get_file_content(3, "app/large.py", ref="abc123")


def test_get_file_content_rejects_invalid_base64(monkeypatch):
    monkeypatch.setattr(
        github_pr,
        "get_headers",
        lambda: {"Authorization": "test"},
    )

    mock_get = Mock(
        return_value=mock_response({
            "encoding": "base64",
            "content": "this-is-not-valid-base64!!!",
            "size": 10,
        })
    )
    monkeypatch.setattr(github_pr.httpx, "get", mock_get)

    with pytest.raises(ValueError, match="Invalid base64 content"):
        github_pr.get_file_content(3, "app/invalid.py", ref="abc123")
