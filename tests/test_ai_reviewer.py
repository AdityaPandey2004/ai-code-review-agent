import httpx
from unittest.mock import Mock

import pytest

from app.services import ai_reviewer


def test_build_prompt_contains_filename_and_source():
    prompt = ai_reviewer.build_prompt(
        "def add(a, b):\n    return a + b",
        "app/example.py",
    )

    assert "app/example.py" in prompt
    assert "def add(a, b):" in prompt
    assert "confidence is at least 0.80" in prompt


def test_review_code_returns_parsed_response(monkeypatch):
    expected = Mock()

    mock_generate = Mock(
        return_value=Mock(parsed=expected)
    )

    monkeypatch.setattr(
        ai_reviewer.client.models,
        "generate_content",
        mock_generate,
    )

    result = ai_reviewer.review_code(
        "print('hello')",
        "example.py",
    )

    assert result is expected
    mock_generate.assert_called_once()


def test_review_code_validates_response_text(monkeypatch):
    expected = ai_reviewer.ReviewResult(
        findings=[],
        summary="No issues found",
        overall_risk="low",
    )

    mock_generate = Mock(
        return_value=Mock(
            parsed=None,
            text=expected.model_dump_json(),
        )
    )

    monkeypatch.setattr(
        ai_reviewer.client.models,
        "generate_content",
        mock_generate,
    )

    result = ai_reviewer.review_code(
        "print('hello')",
        "example.py",
    )

    assert result == expected


def test_review_code_retries_server_error(monkeypatch):
    server_error = ai_reviewer.errors.ServerError(
        503,
        {"error": {"message": "Temporary server error"}},
    )

    expected = Mock()

    successful_response = Mock(parsed=expected)

    mock_generate = Mock(
        side_effect=[server_error, successful_response]
    )

    mock_sleep = Mock()

    monkeypatch.setattr(
        ai_reviewer.client.models,
        "generate_content",
        mock_generate,
    )
    monkeypatch.setattr(
        ai_reviewer.time,
        "sleep",
        mock_sleep,
    )

    result = ai_reviewer.review_code(
        "print('hello')",
        "example.py",
    )

    assert result is expected
    assert mock_generate.call_count == 2
    mock_sleep.assert_called_once_with(10)


def test_review_code_raises_after_three_server_errors(monkeypatch):
    server_error = ai_reviewer.errors.ServerError(
        503,
        {"error": {"message": "Temporary server error"}},
    )

    mock_generate = Mock(side_effect=server_error)
    mock_sleep = Mock()

    monkeypatch.setattr(
        ai_reviewer.client.models,
        "generate_content",
        mock_generate,
    )
    monkeypatch.setattr(
        ai_reviewer.time,
        "sleep",
        mock_sleep,
    )

    with pytest.raises(ai_reviewer.errors.ServerError):
        ai_reviewer.review_code(
            "print('hello')",
            "example.py",
        )

    assert mock_generate.call_count == 3
    assert [call.args[0] for call in mock_sleep.call_args_list] == [
        10,
        20,
    ]


def test_review_code_does_not_retry_other_exceptions(monkeypatch):
    mock_generate = Mock(
        side_effect=ValueError("Invalid response")
    )
    mock_sleep = Mock()

    monkeypatch.setattr(
        ai_reviewer.client.models,
        "generate_content",
        mock_generate,
    )
    monkeypatch.setattr(
        ai_reviewer.time,
        "sleep",
        mock_sleep,
    )

    with pytest.raises(ValueError, match="Invalid response"):
        ai_reviewer.review_code(
            "print('hello')",
            "example.py",
        )

    mock_generate.assert_called_once()
    mock_sleep.assert_not_called()

def test_review_code_retries_network_error(monkeypatch):
    network_error = httpx.RemoteProtocolError(
        "Server disconnected without sending a response"
    )

    expected = Mock()
    successful_response = Mock(parsed=expected)

    mock_generate = Mock(
        side_effect=[network_error, successful_response]
    )
    mock_sleep = Mock()

    monkeypatch.setattr(
        ai_reviewer.client.models,
        "generate_content",
        mock_generate,
    )
    monkeypatch.setattr(
        ai_reviewer.time,
        "sleep",
        mock_sleep,
    )

    result = ai_reviewer.review_code(
        "print('hello')",
        "example.py",
    )

    assert result is expected
    assert mock_generate.call_count == 2
    mock_sleep.assert_called_once_with(10)
