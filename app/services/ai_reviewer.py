# AI REVIEW AGENT
import os
import time

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from app.schemas.review import ReviewResult

load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options=types.HttpOptions(
        timeout=60_000,
    ),
)




def build_prompt(source_code: str, filename: str) -> str:
    return f"""You are a senior Python code reviewer performing a rigorous
production code review.

PROJECT ARCHITECTURE AND DATA CONTRACT:

This project uses Pydantic models and Python dictionaries together.
The following data structures are important:

1. ReviewFinding is a Pydantic BaseModel defined in
   app/schemas/review.py. Its fields include:
   category, severity, title, description, suggested_fix,
   confidence, start_line, and end_line.

2. ReviewResult is a Pydantic BaseModel containing:
   findings: list[ReviewFinding]
   summary: str
   overall_risk: ReviewSeverity

3. review_pull_request() returns a Python dictionary containing
   PR metadata and a "reviews" list.

4. Each item in result["reviews"] is a Python dictionary.
   Its keys include:
   "filename", "findings", and "changed_lines".

5. Each item in file_review["findings"] is a ReviewFinding
   Pydantic object, NOT a dictionary.

6. Therefore, the following access patterns are intentional:
   result["reviews"]
   file_review["findings"]
   file_review["changed_lines"]
   finding.start_line
   finding.end_line
   finding.severity
   finding.title
   finding.description
   finding.suggested_fix

Do not report these access patterns as bugs.

These contracts describe the known project architecture.
When reviewing another file, still inspect its actual code
and do not assume every variable has these types.

REVIEW OBJECTIVES:

Review the complete source file for genuine:
- Bugs and incorrect logic
- Security vulnerabilities
- Performance problems
- Reliability issues
- Maintainability problems that create concrete engineering risks

STRICT REVIEW RULES:

1. Report only demonstrable, actionable problems.
2. Never invent bugs or assume code behaves incorrectly without evidence.
3. Trace variable types and data structures before reporting access errors.
4. Distinguish Pydantic models, dataclasses, ordinary objects, and dictionaries.
5. Consider surrounding control flow and exception handling.
6. Do not report generic recommendations as bugs.
7. Do not recommend asynchronous programming or parallel execution
   without a concrete requirement and meaningful benefit.
8. Do not report reasonable test assumptions as bugs.
9. Do not exaggerate severity.
10. Do not report style preferences or subjective opinions.
11. Every finding must identify exact source lines.
12. Suggested fixes must match the actual implementation.
13. If uncertain whether a problem is genuine, omit it.
14. Do not label in-memory tracking or caching as a memory leak
    merely because entries are retained. Explain the actual impact
    and distinguish an MVP limitation from a demonstrated failure.
15. Do not report a hypothetical scalability concern as a functional bug.

SEVERITY GUIDELINES:

- CRITICAL: Severe security vulnerabilities, data loss, or major
  failures affecting core functionality.
- HIGH: Significant bugs, exploitable vulnerabilities, or major
  reliability failures.
- MEDIUM: Genuine functional or reliability problems with limited impact.
- LOW: Minor but concrete issues with limited impact.

CONFIDENCE:
- Report findings only when confidence is at least 0.80.
- Confidence must reflect evidence, not speculation.

LINE NUMBERS:
- Use original line numbers from the complete file.
- start_line and end_line must correspond to actual source lines.

If no genuine problems exist, return an empty findings list.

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

            if response.parsed is not None:
                print("Gemini response received!", flush=True)
                return response.parsed

            result = ReviewResult.model_validate_json(response.text)

            print("Gemini response received!", flush=True)
            return result

        except (
            errors.ServerError,
            httpx.TransportError,
            ConnectionError,
            TimeoutError,
            OSError,
        ) as exc:
            print(
                f"Temporary Gemini/network error: {exc}",
                flush=True,
            )

            if attempt == max_attempts:
                raise

            wait_seconds = 10 * (2 ** (attempt - 1))

            print(
                f"Retrying in {wait_seconds} seconds...",
                flush=True,
            )

            time.sleep(wait_seconds)
