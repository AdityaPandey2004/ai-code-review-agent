
from app.services.github_pr import (
    get_pull_request_files,
    get_file_content,
)

from app.services.code_parser import extract_functions


def main():
    pr_number = 1

    files = get_pull_request_files(pr_number)

    for file in files:
        filename = file["filename"]

        if not filename.endswith(".py"):
            continue

        print("\n================================")
        print("ANALYSING:", filename)
        print("================================")

        source_code = get_file_content(pr_number, filename)

        functions = extract_functions(source_code)

        for function in functions:
            print("\nFunction:", function["name"])
            print("Lines:", function["start_line"], "-", function["end_line"])
            print("Code:")
            print(function["code"])


if __name__ == "__main__":
    main()
