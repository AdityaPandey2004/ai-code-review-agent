
DOMAIN_CASES = [
    # API / DATABASE

    {
        "name": "api_sql_injection",
        "source_code": '''
import sqlite3

def get_user(connection: sqlite3.Connection, username: str):
    query = f"SELECT * FROM users WHERE username = '{username}'"
    return connection.execute(query).fetchone()
''',
        "expected_bug": True,
        "expected_issue": "SQL injection through string interpolation",
    },
    {
        "name": "api_parameterized_query",
        "source_code": '''
import sqlite3

def get_user(connection: sqlite3.Connection, username: str):
    query = "SELECT * FROM users WHERE username = ?"
    return connection.execute(query, (username,)).fetchone()
''',
        "expected_bug": False,
        "expected_issue": None,
    },

    # AUTHENTICATION

    {
        "name": "authentication_insecure_token_check",
        "source_code": '''
def is_authenticated(token: str | None) -> bool:
    return token is not None
''',
        "expected_bug": True,
        "expected_issue": "accepts any non-empty token without validating it",
    },
    {
        "name": "authentication_token_validation",
        "source_code": '''
import hmac

def is_authenticated(token: str, expected_token: str) -> bool:
    return hmac.compare_digest(token, expected_token)
''',
        "expected_bug": False,
        "expected_issue": None,
    },

    # FILE HANDLING

    {
        "name": "file_path_traversal",
        "source_code": '''
from pathlib import Path

def read_user_file(filename: str) -> str:
    base_directory = Path("/srv/user_files")
    file_path = base_directory / filename
    return file_path.read_text()
''',
        "expected_bug": True,
        "expected_issue": "untrusted filename can escape the intended directory",
    },
    {
        "name": "file_safe_path_validation",
        "source_code": '''
from pathlib import Path

def read_user_file(filename: str) -> str:
    base_directory = Path("/srv/user_files").resolve()
    file_path = (base_directory / filename).resolve()

    if not file_path.is_relative_to(base_directory):
        raise ValueError("Invalid file path")

    return file_path.read_text()
''',
        "expected_bug": False,
        "expected_issue": None,
    },

    # DATA PROCESSING

    {
        "name": "data_incorrect_aggregation",
        "source_code": '''
def calculate_average(values: list[float]) -> float:
    total = sum(values)
    return total / (len(values) - 1)
''',
        "expected_bug": True,
        "expected_issue": "incorrect denominator produces wrong average",
    },
    {
        "name": "data_correct_aggregation",
        "source_code": '''
def calculate_average(values: list[float]) -> float:
    if not values:
        raise ValueError("Values cannot be empty")

    return sum(values) / len(values)
''',
        "expected_bug": False,
        "expected_issue": None,
    },
]
