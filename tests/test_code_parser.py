from app.services.code_parser import extract_functions


def test_extract_single_function():
    source_code = """def add(a, b):
    return a + b
"""

    functions = extract_functions(source_code)

    assert len(functions) == 1
    assert functions[0]["name"] == "add"
    assert functions[0]["start_line"] == 1
    assert functions[0]["end_line"] == 2
    assert functions[0]["code"] == source_code.strip()


def test_extract_multiple_functions():
    source_code = """def add(a, b):
    return a + b


def subtract(a, b):
    return a - b
"""

    functions = extract_functions(source_code)

    assert len(functions) == 2
    assert functions[0]["name"] == "add"
    assert functions[1]["name"] == "subtract"


def test_extract_no_functions():
    source_code = """x = 10
y = 20
print(x + y)
"""

    functions = extract_functions(source_code)

    assert functions == []