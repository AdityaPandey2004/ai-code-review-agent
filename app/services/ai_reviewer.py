# AI REVIEW AGENT
import os
import re
import time

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from app.schemas.review import MIN_CONFIDENCE, ReviewResult

load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options=types.HttpOptions(
        timeout=60_000,
    ),
)





def format_source_with_line_numbers(source_code: str) -> str:
    """Prefix source lines with 1-based line numbers and collapse long blank gaps."""
    if not source_code:
        return ""

    raw_lines = re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+", source_code)
    numbered_lines = [
        (idx, line.rstrip("\r\n"))
        for idx, line in enumerate(raw_lines, start=1)
    ]

    output: list[str] = []
    i = 0
    while i < len(numbered_lines):
        line_no, text = numbered_lines[i]
        if text != "":
            output.append(f"{line_no}: {text}")
            i += 1
            continue

        run_start = i
        while i < len(numbered_lines) and numbered_lines[i][1] == "":
            i += 1
        run_len = i - run_start

        if run_len >= 4:
            first_no = numbered_lines[run_start][0]
            last_no = numbered_lines[i - 1][0]
            output.append(f"{first_no}: ")
            output.append(f"... (lines {first_no + 1}-{last_no - 1} omitted)")
            output.append(f"{last_no}: ")
        else:
            for j in range(run_start, i):
                blank_no = numbered_lines[j][0]
                output.append(f"{blank_no}: ")

    return "\n".join(output)


def build_prompt(source_code: str, filename: str) -> str:
    numbered_source = format_source_with_line_numbers(source_code)
    return f"""You are a senior Python engineer performing a rigorous
production code review.

PROJECT ARCHITECTURE AND DATA CONTRACT:

This project uses Pydantic models and Python dictionaries together.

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
   Its keys include filename, findings, and changed_lines.

5. Each item in file_review["findings"] is a ReviewFinding
   Pydantic object, NOT a dictionary.

6. These access patterns are intentional:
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

REVIEW OBJECTIVES:

Review the provided Python source code for genuine:
- Bugs and incorrect logic
- Security vulnerabilities
- Performance problems
- Reliability issues
- Maintainability problems creating concrete engineering risks

SYSTEMATIC FUNCTION-BY-FUNCTION ANALYSIS:

Before producing findings, internally inspect every function
and method in the source file.

For each function:

1. Understand its apparent purpose from its name, parameters,
   return type, docstring, callers, and surrounding code.
2. Trace its inputs through the implementation.
3. Verify that its actual return value matches its apparent
   purpose and declared return type.
4. Check mathematical expressions, operators, formulas,
   comparisons, and boolean conditions for logical correctness.
5. Check boundary cases, including empty collections, zero,
   negative values, maximum/minimum values, and invalid inputs
   where relevant.
6. Check whether conditional branches can become impossible,
   unreachable, or produce incorrect results.
7. Check whether exceptions can occur for reasonable inputs.
8. Verify that calculations use the correct quantities and
   units, and that intermediate results are used correctly.
9. Consider whether the function's output is consistent with
   its name and expected behavior.

Do not merely check whether the code runs without exceptions.
Code can be syntactically valid and still produce incorrect
business or mathematical results.

For example, a function named calculate_discounted_price
that returns only the discount amount instead of the final
discounted price has a functional logic bug, even though
its calculation is valid Python.

This example illustrates the type of reasoning required.
Do not report it unless the actual source code demonstrates it.

STRICT REVIEW RULES:

1. Report only demonstrable, actionable problems.
2. Never invent bugs or assume incorrect behavior without evidence.
3. Trace variable types and data structures before reporting
   access errors.
4. Distinguish Pydantic models, dataclasses, ordinary objects,
   and dictionaries.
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
    merely because entries are retained.
15. Do not report hypothetical scalability concerns as functional bugs.
16. Avoid duplicate findings for the same underlying problem.

SEVERITY GUIDELINES:

- CRITICAL: Severe security vulnerabilities, data loss, or major
  failures affecting core functionality.
- HIGH: Significant bugs, exploitable vulnerabilities, or major
  reliability failures.
- MEDIUM: Genuine functional or reliability problems with limited impact.
- LOW: Minor but concrete issues with limited impact.

CONFIDENCE:

- Report findings only when confidence is at least {MIN_CONFIDENCE:.2f}.
- Confidence must reflect evidence, not speculation.

LINE NUMBERS:

- Each source line below is prefixed with its original 1-based line number (`<line_number>: `).
- Always use those exact prefixed original line numbers for start_line and end_line.
- Unrelated function bodies or long blank spans may be marked omitted (`... # body omitted` or `... (lines X-Y omitted)`); do not report omission markers as bugs.
- Keep the line range as narrow as possible while covering the issue.

If no genuine problems exist, return an empty findings list.

Filename: {filename}

Source code (with original 1-based line numbers):
{numbered_source}
"""


def _parse_gemini_response(response) -> ReviewResult:
    parsed = getattr(response, "parsed", None)
    if parsed is not None:
        if isinstance(parsed, ReviewResult):
            return parsed
        if isinstance(parsed, dict):
            try:
                return ReviewResult.model_validate(parsed)
            except ValidationError as exc:
                raise ValueError(
                    f"Gemini returned invalid review data: {exc}"
                ) from exc
        raise ValueError(
            f"Unexpected parsed Gemini response type: {type(parsed).__name__}"
        )


    try:
        raw_text = getattr(response, "text", None)
    except ValueError as exc:
        raise ValueError(f"Gemini returned no readable text: {exc}") from exc

    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("Gemini returned an empty response")

    try:
        return ReviewResult.model_validate_json(raw_text)
    except ValidationError as exc:
        raise ValueError(
            f"Gemini returned invalid review JSON: {exc}"
        ) from exc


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

            result = _parse_gemini_response(response)
            print("Gemini response received!", flush=True)
            return result

        except errors.ClientError as exc:
            if exc.code != 429:
                raise

            print(
                f"Gemini rate limit reached: {exc}",
                flush=True,
            )

            if attempt == max_attempts:
                raise

            wait_seconds = 15 * (2 ** (attempt - 1))

            print(
                f"Retrying after rate limit in {wait_seconds} seconds...",
                flush=True,
            )

            time.sleep(wait_seconds)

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
