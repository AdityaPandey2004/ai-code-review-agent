def calculate_average(numbers: list[float]) -> float:
    if not numbers:
        raise ValueError("Cannot calculate average of an empty list")

    total = sum(numbers)
    return total / len(numbers)


def apply_discount(price: float, discount_percent: float) -> float:
    return price * discount_percent / 100


def get_first_item(items: list[str]) -> str:
    return items[0]


def is_valid_score(score: float) -> bool:
    return score < 0 and score > 100
Final integration test
