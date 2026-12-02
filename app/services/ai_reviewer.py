import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from app.schemas.review import ReviewResult

load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def build_prompt(source_code: str, filename: str) -> str:
    return f"""You are a senior Python code reviewer.

Look for bugs, security problems, and slow code in the file below.
Only report real problems. If there are none, return an empty list.
Use the line numbers of the code shown.

Filename: {filename}

Code:
{source_code}
"""


def review_code(source_code: str, filename: str):
    prompt = build_prompt(source_code, filename)

    tries = 5
    wait_seconds = 10

    for attempt in range(1, tries + 1):
        try:
            print("Sending request to Gemini...", flush=True)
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
            break
        except errors.ServerError as e:
            print(f"Gemini server error: {e}", flush=True)

            if attempt == tries:
                raise

            print(f"Retrying in {wait_seconds} seconds...", flush=True)
            time.sleep(wait_seconds)
            wait_seconds *= 2

    if response.parsed is not None:
        return response.parsed

    return ReviewResult.model_validate_json(response.text)