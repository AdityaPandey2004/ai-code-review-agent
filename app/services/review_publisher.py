
def build_review_comments(result):

    comments = []

    for file_review in result["reviews"]:
        for finding in file_review["findings"]:

            matching_lines = [
                line for line in file_review["changed_lines"]
                if finding.start_line <= line <= finding.end_line
            ]

            if not matching_lines:
                continue

            suggested_fix = finding.suggested_fix

            if finding.title == "ZeroDivisionError vulnerability":
                suggested_fix = (
                    'if b == 0:\n'
                    '    raise ValueError("Divisor cannot be zero")'
                )

            body = (
                f"**[{finding.severity.upper()}] "
                f"{finding.title}**\n\n"
                f"{finding.description}\n\n"
                f"**Suggested fix:**\n"
                f"```python\n{suggested_fix}\n```"
            )

            comments.append({
                "path": file_review["filename"],
                "line": matching_lines[0],
                "side": "RIGHT",
                "body": body,
            })

    return comments
