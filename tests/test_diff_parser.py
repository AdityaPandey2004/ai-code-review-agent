from app.services.diff_parser import (
    extract_changed_line_numbers,
    find_affected_functions,
)


def test_extract_added_lines():
    patch = """@@ -1,3 +1,4 @@
 def add(a, b):
+    print("Adding numbers")
     return a + b
"""

    changed_lines = extract_changed_line_numbers(patch)

    assert changed_lines == [2]


def test_extract_modified_lines():
    patch = """@@ -1,3 +1,3 @@
 def add(a, b):
-    return a - b
+    return a + b
"""

    changed_lines = extract_changed_line_numbers(patch)

    assert changed_lines == [2]


def test_extract_lines_from_multiple_hunks():
    patch = """@@ -1,3 +1,4 @@
 def add(a, b):
+    print("Adding")
     return a + b
@@ -10,3 +11,4 @@
 def subtract(a, b):
+    print("Subtracting")
     return a - b
"""

    changed_lines = extract_changed_line_numbers(patch)

    assert changed_lines == [2, 12]


def test_no_changed_lines():
    patch = """@@ -1,3 +1,3 @@
 def add(a, b):
     return a + b
"""

    changed_lines = extract_changed_line_numbers(patch)

    assert changed_lines == []


def test_find_affected_functions():
    functions = [
        {"name": "add", "start_line": 1, "end_line": 3},
        {"name": "subtract", "start_line": 5, "end_line": 7},
        {"name": "multiply", "start_line": 9, "end_line": 11},
    ]

    changed_lines = [2, 10]

    affected = find_affected_functions(changed_lines, functions)

    assert [function["name"] for function in affected] == [
        "add",
        "multiply",
    ]


def test_no_affected_functions():
    functions = [
        {"name": "add", "start_line": 1, "end_line": 3},
    ]

    changed_lines = [10, 15]

    affected = find_affected_functions(changed_lines, functions)

    assert affected == []

def test_extract_added_line_starting_with_plus():
    patch = """@@ -1,1 +1,2 @@
 existing
+++value
"""

    changed_lines = extract_changed_line_numbers(patch)

    assert changed_lines == [2]


def test_extract_removed_line_starting_with_double_minus():
    patch = """@@ -1,2 +1,1 @@
 existing
---old_value
"""

    changed_lines = extract_changed_line_numbers(patch)

    assert changed_lines == []


def test_ignore_diff_metadata_and_no_newline_marker():
    patch = """diff --git a/example.py b/example.py
index 1234567..abcdefg 100644
--- a/example.py
+++ b/example.py
@@ -1,1 +1,1 @@
-old_value
+new_value
\\ No newline at end of file
"""

    changed_lines = extract_changed_line_numbers(patch)

    assert changed_lines == [1]
