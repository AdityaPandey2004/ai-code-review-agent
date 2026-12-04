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