
from app.services.github_pr import (
    get_pull_request_files,
    get_file_content,
)

from app.services.code_parser import extract_functions

from app.services.diff_parser import (
    extract_changed_line_numbers,
    find_affected_functions,
)


def main():

    pr_number = 1

    files = get_pull_request_files(pr_number)

    for file in files:

        if not file["filename"].endswith(".py"):
            continue

        print("\n================================")
        print("FILE:", file["filename"])
        print("================================")

        patch = file.get("patch")

        if not patch:
            print("No diff patch available.")
            continue

        changed_lines = extract_changed_line_numbers(patch)

        print("Changed lines:", changed_lines)

        source_code = get_file_content(
            pr_number,
            file["filename"],
        )

        functions = extract_functions(source_code)

        affected = find_affected_functions(
            changed_lines,
            functions,
        )

        print("\nAffected functions:")

        for function in affected:
            print(
                function["name"],
                "| Lines:",
                function["start_line"],
                "-",
                function["end_line"],
            )


if __name__ == "__main__":
    main()
