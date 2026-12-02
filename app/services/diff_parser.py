
import re


def extract_changed_line_numbers(patch: str):
    """
    Extract line numbers in the new file that were added
    or modified in a unified Git diff.
    """

    changed_lines = []
    new_line = None

    for line in patch.splitlines():

        if line.startswith("@@"):
            match = re.search(r"\+(\d+)(?:,\d+)?", line)

            if match:
                new_line = int(match.group(1))

            continue

        if new_line is None:
            continue

        if line.startswith("+++"):
            continue

        if line.startswith("---"):
            continue

        if line.startswith("+"):
            changed_lines.append(new_line)
            new_line += 1

        elif line.startswith("-"):
            continue

        elif line.startswith("\\"):
            continue

        else:
            new_line += 1

    return changed_lines


def find_affected_functions(changed_lines, functions):

    affected = []

    for function in functions:
        for line in changed_lines:

            if (
                function["start_line"]
                <= line
                <= function["end_line"]
            ):
                affected.append(function)
                break

    return affected
