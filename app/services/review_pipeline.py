
from app.services.github_pr import (
    get_pull_request,
    get_pull_request_files,
    get_file_content,
)
from app.services.diff_parser import (
    extract_changed_line_numbers,
    find_affected_functions,
)
from app.services.code_parser import extract_functions
from app.services.ai_reviewer import review_code


def review_pull_request(pr_number: int):

    # Fetch PR information
    pr = get_pull_request(pr_number)
    files = get_pull_request_files(pr_number)
    head_sha = pr["head"]["sha"]

    all_reviews = []

    for file in files:

        filename = file["filename"]

        # Only review Python files
        if not filename.endswith(".py"):
            continue

        # Skip deleted files and files without patches
        if file["status"] == "removed" or not file.get("patch"):
            continue

        print(f"\nReviewing: {filename}", flush=True)

        # Extract changed lines
        changed_lines = extract_changed_line_numbers(file["patch"])

        if not changed_lines:
            continue

        # Fetch latest file content from PR head
        source_code = get_file_content(pr_number, filename)

        # Extract functions
        functions = extract_functions(source_code)

        # Identify affected functions
        affected_functions = find_affected_functions(
            changed_lines,
            functions,
        )

        file_findings = []

        # Review each affected function separately
        for function in affected_functions:

            result = review_code(
                source_code=function["code"],
                filename=filename,
            )

            # Convert function-relative line numbers
            # into original file line numbers
            offset = function["start_line"] - 1

            for finding in result.findings:

                adjusted_start = finding.start_line + offset
                adjusted_end = finding.end_line + offset

                # Keep findings that overlap changed lines
                matching_lines = [
                    line for line in changed_lines
                    if adjusted_start <= line <= adjusted_end
                ]

                if not matching_lines:
                    continue

                adjusted_finding = finding.model_copy(
                    update={
                        "start_line": adjusted_start,
                        "end_line": adjusted_end,
                    }
                )

                file_findings.append(adjusted_finding)

        all_reviews.append({
            "filename": filename,
            "changed_lines": changed_lines,
            "findings": file_findings,
        })

    return {
        "pr_number": pr_number,
        "pr_title": pr["title"],
        "head_sha": head_sha,
        "reviews": all_reviews,
    }
