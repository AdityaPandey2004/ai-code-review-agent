
from app.services.github_pr import (
    get_pull_request,
    get_pull_request_files,
    get_file_content,
)
from app.services.diff_parser import extract_changed_line_numbers
from app.services.ai_reviewer import review_code


def review_pull_request(pr_number: int):
    pr = get_pull_request(pr_number)
    files = get_pull_request_files(pr_number)
    head_sha = pr["head"]["sha"]

    all_reviews = []
    failed_files = []

    for file in files:
        filename = file["filename"]

        if not filename.endswith(".py"):
            continue

        if file["status"] == "removed" or not file.get("patch"):
            continue

        print(f"\nReviewing: {filename}", flush=True)

        changed_lines = extract_changed_line_numbers(file["patch"])

        if not changed_lines:
            continue

        try:
            source_code = get_file_content(pr_number, filename)

            # One Gemini request per changed Python file
            result = review_code(
                source_code=source_code,
                filename=filename,
            )

            file_findings = []

            for finding in result.findings:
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
