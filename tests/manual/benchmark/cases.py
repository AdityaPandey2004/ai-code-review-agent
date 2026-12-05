
CASES = [
    # BUGGY CASES
    {
        "name": "empty_list_indexing",
        "source_code": """
def get_first_item(items: list[str]) -> str:
    return items[0]
""",
        "expected_bug": True,
        "expected_issue": "empty list",
    },
    {
        "name": "impossible_condition",
        "source_code": """
def is_valid_score(score: float) -> bool:
    return score < 0 and score > 100
""",
        "expected_bug": True,
        "expected_issue": "impossible condition",
    },
    {
        "name": "discount_calculation",
        "source_code": """
def apply_discount(price: float, discount_percent: float) -> float:
    \"\"\"Return the final price after applying a percentage discount.\"\"\"
    return price * discount_percent / 100
""",
        "expected_bug": True,
        "expected_issue": "incorrect discounted price",
    },
    {
        "name": "division_by_zero",
        "source_code": """
def calculate_ratio(total: float, count: int) -> float:
    return total / count
""",
        "expected_bug": True,
        "expected_issue": "division by zero",
    },
    {
        "name": "off_by_one",
        "source_code": """
def get_last_item(items: list[str]) -> str:
    return items[len(items)]
""",
        "expected_bug": True,
        "expected_issue": "out of range index",
    },
    {
        "name": "wrong_comparison",
        "source_code": """
def is_adult(age: int) -> bool:
    return age > 18
""",
        "expected_bug": True,
        "expected_issue": "age 18 incorrectly rejected",
    },
    {
        "name": "incorrect_percentage",
        "source_code": """
def calculate_percentage(part: float, total: float) -> float:
    \"\"\"Return what percentage part is of total.\"\"\"
    return total / part * 100
""",
        "expected_bug": True,
        "expected_issue": "reversed percentage calculation",
    },
    {
        "name": "wrong_list_removal",
        "source_code": """
def remove_item(items: list[int], target: int) -> list[int]:
    items.remove(items[0])
    return items
""",
        "expected_bug": True,
        "expected_issue": "removes first item instead of target",
    },
    {
        "name": "incorrect_range",
        "source_code": """
def sum_numbers(n: int) -> int:
    total = 0
    for i in range(1, n):
        total += i
    return total
""",
        "expected_bug": True,
        "expected_issue": "excludes n from sum",
    },
    {
        "name": "wrong_boolean_operator",
        "source_code": """
def is_valid_age(age: int) -> bool:
    return age >= 18 or age <= 60
""",
        "expected_bug": True,
        "expected_issue": "condition accepts invalid ages",
    },
    {
        "name": "mutable_default_argument",
        "source_code": """
def append_tag(tag: str, tags: list[str] = []) -> list[str]:
    tags.append(tag)
    return tags
""",
        "expected_bug": True,
        "expected_issue": "mutable default list shared across calls",
    },
    {
        "name": "multi_function_helper_mismatch",
        "source_code": """def calculate_tax(amount: float, tax_rate: float) -> float:
    \"\"\"Return only the tax amount for a subtotal.\"\"\"
    tax = amount * tax_rate
    return tax


def compute_total_with_tax(subtotal: float, tax_rate: float) -> float:
    \"\"\"Return subtotal plus tax.\"\"\"
    return calculate_tax(subtotal, tax_rate)
""",
        "changed_lines": [7, 8, 9],
        "expected_bug": True,
        "expected_issue": "returns tax amount instead of subtotal plus tax",
    },

    # CORRECT CASES
    {
        "name": "correct_average",
        "source_code": """
def calculate_average(numbers: list[float]) -> float:
    if not numbers:
        raise ValueError("Cannot calculate average of an empty list")
    return sum(numbers) / len(numbers)
""",
        "expected_bug": False,
        "expected_issue": None,
    },
    {
        "name": "correct_score_validation",
        "source_code": """
def is_valid_score(score: float) -> bool:
    return 0 <= score <= 100
""",
        "expected_bug": False,
        "expected_issue": None,
    },
    {
        "name": "safe_division",
        "source_code": """
def divide(a: float, b: float) -> float:
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b
""",
        "expected_bug": False,
        "expected_issue": None,
    },
    {
        "name": "correct_last_item",
        "source_code": """
def get_last_item(items: list[str]) -> str:
    if not items:
        raise ValueError("List cannot be empty")
    return items[-1]
""",
        "expected_bug": False,
        "expected_issue": None,
    },
    {
        "name": "correct_adult_check",
        "source_code": """
def is_adult(age: int) -> bool:
    return age >= 18
""",
        "expected_bug": False,
        "expected_issue": None,
    },
    {
        "name": "correct_percentage",
        "source_code": """
def calculate_percentage(part: float, total: float) -> float:
    if total == 0:
        raise ValueError("Total cannot be zero")
    return part / total * 100
""",
        "expected_bug": False,
        "expected_issue": None,
    },
    {
        "name": "correct_list_removal",
        "source_code": """
def remove_item(items: list[int], target: int) -> list[int]:
    return [item for item in items if item != target]
""",
        "expected_bug": False,
        "expected_issue": None,
    },
    {
        "name": "correct_range",
        "source_code": """
def sum_numbers(n: int) -> int:
    return sum(range(1, n + 1))
""",
        "expected_bug": False,
        "expected_issue": None,
    },
    {
        "name": "correct_age_range",
        "source_code": """
def is_valid_age(age: int) -> bool:
    return 18 <= age <= 60
""",
        "expected_bug": False,
        "expected_issue": None,
    },
    {
        "name": "correct_maximum",
        "source_code": """
def find_maximum(numbers: list[int]) -> int:
    if not numbers:
        raise ValueError("List cannot be empty")
    return max(numbers)
""",
        "expected_bug": False,
        "expected_issue": None,
    },
    {
        "name": "safe_default_argument",
        "source_code": """
def append_tag(tag: str, tags: list[str] | None = None) -> list[str]:
    updated = list(tags) if tags is not None else []
    updated.append(tag)
    return updated
""",
        "expected_bug": False,
        "expected_issue": None,
    },
    {
        "name": "multi_function_helper_correct",
        "source_code": """def calculate_tax(amount: float, tax_rate: float) -> float:
    \"\"\"Return only the tax amount for a subtotal.\"\"\"
    tax = amount * tax_rate
    return tax


def compute_total_with_tax(subtotal: float, tax_rate: float) -> float:
    \"\"\"Return subtotal plus tax.\"\"\"
    return subtotal + calculate_tax(subtotal, tax_rate)
""",
        "changed_lines": [7, 8, 9],
        "expected_bug": False,
        "expected_issue": None,
    },
]
