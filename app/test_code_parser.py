
from pathlib import Path

from app.services.code_parser import extract_functions


def main():
    file_path = Path("app/sample_calculator.py")

    source_code = file_path.read_text()

    functions = extract_functions(source_code)

    print("\n--- FUNCTIONS DETECTED ---")

    for function in functions:
        print("\nFunction:", function["name"])
        print("Start line:", function["start_line"])
        print("End line:", function["end_line"])
        print("Code:")
        print(function["code"])


if __name__ == "__main__":
    main()
