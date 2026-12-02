
import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from app.schemas.review import ReviewResult

load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def build_prompt(source_code: str, filename: str) -> str:
    return f"""You are a senior Python code reviewer.

Review this Python file for:
- Actual bugs and incorrect logic
- Security vulnerabilities
- Performance problems
- Reliability issues

Rules:
1. Report only genuine, actionable problems.
2. Do not report stylistic preferences.
3. Do not invent problems.
4. Use ORIGINAL line numbers from the complete file.
5. If no genuine problems exist, return an empty findings list.

Filename: {filename}

Complete source code:
{source_code}
"""


def review_code(source_code: str, filename: str):
    prompt = build_prompt(source_code, filename)

    max_attempts = 3

    for attempt in range(1, max_attempts + 1):
        try:
            print(
                f"Sending request to Gemini "
                f"(attempt {attempt}/{max_attempts})...",
                flush=True,
            )

            response = client.models.generate_content(
                model=MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ReviewResult,
                    temperature=0.2,
                ),
            )

            print("Gemini response received!", flush=True)

            if response.parsed is not None:
                return response.parsed

            return ReviewResult.model_validate_json(response.text)

        except errors.ServerError as exc:
            print(f"Gemini server error: {exc}", flush=True)

            if attempt == max_attempts:
                raise

            wait_seconds = 10 * (2 ** (attempt - 1))

            print(
                f"Retrying in {wait_seconds} seconds...",
                flush=True,
            )

            time.sleep(wait_seconds)
