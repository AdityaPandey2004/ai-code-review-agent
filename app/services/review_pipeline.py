import ast
import re

from app.schemas.review import MIN_CONFIDENCE
from app.services.github_pr import (
    UnsupportedFileError,
    get_pull_request,
    get_pull_request_files,
    get_file_content,
)
from app.services.diff_parser import extract_changed_line_numbers
from app.services.ai_reviewer import review_code


def _split_source_lines(source_code: str) -> list[str]:
    """Split source lines on Python parser line breaks while keeping endings."""
    return re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+", source_code)


def _line_ending(line: str) -> str:
    if line.endswith("\r\n"):
        return "\r\n"
    if line.endswith("\n"):
        return "\n"
    if line.endswith("\r"):
        return "\r"
    return ""


def _body_omit_range(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    lines: list[str],
) -> tuple[int, int, str] | None:
    """Return (omit_start, omit_end, indent) for an unrelated function body."""
    if not node.body or node.end_lineno is None:
        return None

    first_stmt = node.body[0]
    has_docstring = (
        isinstance(first_stmt, ast.Expr)
        and isinstance(first_stmt.value, ast.Constant)
        and isinstance(first_stmt.value.value, str)
    )

    if has_docstring:
        if len(node.body) < 2 or first_stmt.end_lineno is None:
            return None
        body_stmt = node.body[1]
        header_end = first_stmt.end_lineno
    else:
        body_stmt = first_stmt
        header_end = node.lineno

    if body_stmt.lineno <= header_end:
        return None

    stmt_line = lines[body_stmt.lineno - 1]
    leading = stmt_line[:body_stmt.col_offset]
    if leading.strip():
        return None

    omit_start = body_stmt.lineno
    omit_end = node.end_lineno
    if omit_start > omit_end:
        return None

    return omit_start, omit_end, leading


def build_review_source(source_code: str, changed_lines: list[int]) -> str:
    """
    Preserve full source for changed top-level functions and keep only
    decorators, signatures, and docstrings for unrelated top-level functions,
    preserving original 1-based line numbers.

    Fall back to the full source whenever a changed line is outside a
    top-level function or the source cannot be parsed safely.
    """
    if not changed_lines:
        return source_code

    try:
        tree = ast.parse(source_code)
    except SyntaxError:
        return source_code

    lines = _split_source_lines(source_code)
    if not lines:
        return source_code

    top_level_functions: list[
        tuple[ast.FunctionDef | ast.AsyncFunctionDef, int, int]
    ] = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.end_lineno is None or node.end_lineno > len(lines):
                return source_code

            start_line = node.lineno
            if node.decorator_list:
                start_line = min(
                    decorator.lineno for decorator in node.decorator_list
                )

            top_level_functions.append((node, start_line, node.end_lineno))

    if not top_level_functions:
        return source_code

    selected_spans = [
        (start, end)
        for _, start, end in top_level_functions
        if any(start <= line <= end for line in changed_lines)
    ]

    if not selected_spans:
        return source_code

    # If any changed line is outside a top-level function (e.g., class method
    # or module-level code), retain the full file for complete context.
    for changed_line in changed_lines:
        if not any(
            start <= changed_line <= end
            for start, end in selected_spans
        ):
            return source_code

    # Stub out unrelated top-level function bodies while keeping signatures,
    # decorators, docstrings, and original line positions intact.
    for node, start, end in top_level_functions:
        if (start, end) in selected_spans:
            continue

        omit_info = _body_omit_range(node, lines)
        if omit_info is None:
            continue

        omit_start, omit_end, indent = omit_info
        lines[omit_start - 1] = (
            f"{indent}...  # body omitted{_line_ending(lines[omit_start - 1])}"
        )
        for line_number in range(omit_start + 1, omit_end + 1):
            lines[line_number - 1] = _line_ending(lines[line_number - 1])

    return "".join(lines)


def review_pull_request(
    pr_number: int,
    expected_head_sha: str | None = None,
):
    pr = get_pull_request(pr_number)
    head_sha = pr["head"]["sha"]

    if expected_head_sha is not None and head_sha != expected_head_sha:
        print(
            f"Skipping PR #{pr_number}: commit {expected_head_sha} "
            f"was superseded by {head_sha}",
            flush=True,
        )
        return {
            "pr_number": pr_number,
            "pr_title": pr["title"],
            "head_sha": head_sha,
            "superseded": True,
            "reviews": [],
        }

    files = get_pull_request_files(pr_number)

    all_reviews = []
    failed_files = []

    for file in files:
        filename = file["filename"]

        if not filename.endswith(".py"):
            continue

        if file.get("status") == "removed":
            continue

        patch = file.get("patch")

        if not isinstance(patch, str) or not patch.strip():
            print(
                f"Skipping {filename}: no diff patch available "
                "(binary or oversized diff)",
                flush=True,
            )
            continue

        print(f"\nReviewing: {filename}", flush=True)

        changed_lines = extract_changed_line_numbers(patch)

        if not changed_lines:
            print(
                f"Skipping {filename}: no added or modified lines in diff",
                flush=True,
            )
            continue

        try:
            source_code = get_file_content(
                pr_number,
                filename,
                ref=head_sha,
            )

            review_source = build_review_source(
                source_code=source_code,
                changed_lines=changed_lines,
            )

            result = review_code(
                source_code=review_source,
                filename=filename,
            )

            file_findings = []

            for finding in result.findings:
                if getattr(finding, "confidence", MIN_CONFIDENCE) < MIN_CONFIDENCE:
                    continue

                matching_lines = [
                    line for line in changed_lines
                    if finding.start_line <= line <= finding.end_line
                ]

                if matching_lines:
                    file_findings.append(finding)

            all_reviews.append({
                "filename": filename,
                "changed_lines": changed_lines,
                "findings": file_findings,
            })

        except UnsupportedFileError as exc:
            print(f"Skipping {filename}: {exc}", flush=True)
            continue

        except Exception as exc:
            print(f"Could not review {filename}: {exc}", flush=True)
            failed_files.append(filename)

    if failed_files:
        raise RuntimeError(
            f"Review incomplete. Failed files: {failed_files}"
        )

    return {
        "pr_number": pr_number,
        "pr_title": pr["title"],
        "head_sha": head_sha,
        "reviews": all_reviews,
    }