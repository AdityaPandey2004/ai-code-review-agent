
from unittest.mock import Mock, mock_open, patch

import pytest

import app.core.github_auth as github_auth


@pytest.fixture(autouse=True)
def reset_token_cache():
    github_auth.clear_token_cache()


def test_create_app_jwt_missing_configuration(monkeypatch):
    monkeypatch.setattr(github_auth, "APP_ID", None)
    monkeypatch.setattr(
        github_auth, "PRIVATE_KEY_PATH", "private-key.pem"
    )

    with pytest.raises(RuntimeError, match="Missing GitHub App configuration"):
        github_auth.create_app_jwt()


def test_create_app_jwt_missing_private_key(monkeypatch, tmp_path):
    monkeypatch.setattr(github_auth, "APP_ID", "6006892")
    monkeypatch.setattr(
        github_auth, "PRIVATE_KEY_PATH", "missing.pem"
    )
    monkeypatch.setattr(github_auth, "PROJECT_ROOT", tmp_path)

    with pytest.raises(FileNotFoundError, match="Private key not found"):
        github_auth.create_app_jwt()


def test_create_app_jwt_success(monkeypatch, tmp_path):
    key_path = tmp_path / "private-key.pem"
    key_path.write_text("fake-private-key")

    monkeypatch.setattr(github_auth, "APP_ID", "6006892")
    monkeypatch.setattr(
        github_auth, "PRIVATE_KEY_PATH", "private-key.pem"
    )
    monkeypatch.setattr(github_auth, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(github_auth.time, "time", lambda: 1000)

    mock_encode = Mock(return_value="test-jwt")

    monkeypatch.setattr(github_auth.jwt, "encode", mock_encode)

    result = github_auth.create_app_jwt()

    assert result == "test-jwt"

    mock_encode.assert_called_once_with(
        {
            "iat": 940,
            "exp": 1540,
            "iss": "6006892",
        },
        "fake-private-key",
        algorithm="RS256",
    )


def test_get_installation_token_missing_account(monkeypatch):
    monkeypatch.setattr(github_auth, "GITHUB_ACCOUNT", None)

    with pytest.raises(RuntimeError, match="GITHUB_ACCOUNT is missing"):
        github_auth.get_installation_token()


def test_get_installation_token_no_matching_installation(monkeypatch):
    monkeypatch.setattr(github_auth, "GITHUB_ACCOUNT", "AdityaPandey2004")
    monkeypatch.setattr(
        github_auth, "create_app_jwt", lambda: "test-jwt"
    )

    mock_client = Mock()
    mock_response = Mock()

    mock_response.json.return_value = [
        {"id": 123, "account": {"login": "another-account"}}
    ]
    mock_response.raise_for_status.return_value = None

    mock_client.get.return_value = mock_response

    context_manager = Mock()
    context_manager.__enter__ = Mock(return_value=mock_client)
    context_manager.__exit__ = Mock(return_value=None)

    with patch.object(
        github_auth.httpx,
        "Client",
        return_value=context_manager,
    ):
        with pytest.raises(
            RuntimeError,
            match="No installation found",
        ):
            github_auth.get_installation_token()

    mock_client.post.assert_not_called()


def test_get_installation_token_success(monkeypatch):
    monkeypatch.setattr(github_auth, "GITHUB_ACCOUNT", "AdityaPandey2004")
    monkeypatch.setattr(
        github_auth, "create_app_jwt", lambda: "test-jwt"
    )

    mock_client = Mock()

    installations_response = Mock()
    installations_response.json.return_value = [
        {
            "id": 12345,
            "account": {"login": "adityapandey2004"},
        }
    ]
    installations_response.raise_for_status.return_value = None

    token_response = Mock()
    token_response.json.return_value = {"token": "installation-token"}
    token_response.raise_for_status.return_value = None

    mock_client.get.return_value = installations_response
    mock_client.post.return_value = token_response

    context_manager = Mock()
    context_manager.__enter__ = Mock(return_value=mock_client)
    context_manager.__exit__ = Mock(return_value=None)

    with patch.object(
        github_auth.httpx,
        "Client",
        return_value=context_manager,
    ):
        result = github_auth.get_installation_token()

    assert result == "installation-token"

    mock_client.get.assert_called_once()
    mock_client.post.assert_called_once()

    assert "12345" in mock_client.post.call_args.args[0]


def test_get_installation_token_caches_valid_token(monkeypatch):
    monkeypatch.setattr(github_auth, "GITHUB_ACCOUNT", "AdityaPandey2004")
    monkeypatch.setattr(github_auth, "create_app_jwt", lambda: "test-jwt")

    mock_client = Mock()
    installations_response = Mock()
    installations_response.json.return_value = [
        {"id": 12345, "account": {"login": "adityapandey2004"}}
    ]
    installations_response.raise_for_status.return_value = None

    token_response = Mock()
    token_response.json.return_value = {"token": "cached-token"}
    token_response.raise_for_status.return_value = None

    mock_client.get.return_value = installations_response
    mock_client.post.return_value = token_response

    context_manager = Mock()
    context_manager.__enter__ = Mock(return_value=mock_client)
    context_manager.__exit__ = Mock(return_value=None)

    with patch.object(
        github_auth.httpx,
        "Client",
        return_value=context_manager,
    ) as mock_client_cls:
        first = github_auth.get_installation_token()
        second = github_auth.get_installation_token()

    assert first == "cached-token"
    assert second == "cached-token"
    mock_client_cls.assert_called_once()
