
import time

from app.schemas.review import MIN_CONFIDENCE
from app.services.ai_reviewer import review_code
from app.services.review_pipeline import build_review_source
from tests.manual.benchmark.cases import CASES as BASE_CASES
from tests.manual.benchmark.domain_cases import DOMAIN_CASES


CASES = BASE_CASES + DOMAIN_CASES


def _filter_findings(findings, changed_lines):
    eligible = [
        finding
        for finding in findings
        if finding.confidence >= MIN_CONFIDENCE
    ]

    if not changed_lines:
        return eligible

    return [
        finding
        for finding in eligible
        if any(
            finding.start_line <= line <= finding.end_line
            for line in changed_lines
        )
    ]


def run_benchmark():
    true_positives = 0
    false_positives = 0
    false_negatives = 0
    true_negatives = 0
    errors_count = 0

    print("=" * 65)
    print("AI CODE REVIEW AGENT — BENCHMARK")
    print(f"Total cases: {len(CASES)}")
    print("=" * 65)

    for index, case in enumerate(CASES, start=1):
        if index > 1:
            print("\nWaiting 5 seconds to respect Gemini rate limits...")
            time.sleep(5)

        print(f"\n[{index}/{len(CASES)}] {case['name']}")

        changed_lines = case.get("changed_lines", [])

        try:
            source_to_review = (
                build_review_source(case["source_code"], changed_lines)
                if changed_lines
                else case["source_code"]
            )

            result = review_code(
                source_code=source_to_review,
                filename=f"{case['name']}.py",
            )

            findings = _filter_findings(
                result.findings,
                changed_lines,
            )

            detected_bug = len(findings) > 0
            expected_bug = case["expected_bug"]

            if expected_bug and detected_bug:
                true_positives += 1
                outcome = "TRUE POSITIVE"
            elif not expected_bug and detected_bug:
                false_positives += 1
                outcome = "FALSE POSITIVE"
            elif expected_bug and not detected_bug:
                false_negatives += 1
                outcome = "FALSE NEGATIVE"
            else:
                true_negatives += 1
                outcome = "TRUE NEGATIVE"

            print(f"Expected bug: {expected_bug}")
            print(f"Expected issue: {case.get('expected_issue')}")
            print(f"Result: {outcome}")

            if findings:
                print("Findings:")

                for finding in findings:
                    print(f"  Title: {finding.title}")
                    print(f"  Description: {finding.description}")
                    print(
                        f"  Lines: {finding.start_line}-{finding.end_line}"
                    )
                    print(f"  Confidence: {finding.confidence}")
                    print(f"  Suggested fix: {finding.suggested_fix}")
            else:
                print("Findings: none")

        except Exception as error:
            errors_count += 1
            print(f"ERROR: {type(error).__name__}: {error}")

    evaluated = (
        true_positives
        + false_positives
        + false_negatives
        + true_negatives
    )

    precision = (
        true_positives / (true_positives + false_positives)
        if true_positives + false_positives
        else 0
    )

    recall = (
        true_positives / (true_positives + false_negatives)
        if true_positives + false_negatives
        else 0
    )

    f1_score = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0
    )

    print("\n" + "=" * 65)
    print("BENCHMARK SUMMARY")
    print("=" * 65)

    print(f"Total cases:       {len(CASES)}")
    print(f"Evaluated:         {evaluated}")
    print(f"Errors:            {errors_count}")
    print(f"True positives:    {true_positives}")
    print(f"False positives:   {false_positives}")
    print(f"False negatives:   {false_negatives}")
    print(f"True negatives:    {true_negatives}")
    print(f"Precision:         {precision:.2%}")
    print(f"Recall:            {recall:.2%}")
    print(f"F1 score:          {f1_score:.2%}")

    print("\nInterpretation:")
    print(
        "These metrics measure whether the agent returned at least one "
        "qualifying finding for buggy cases and no findings for clean cases."
    )
    print(
        "They do not verify that each finding identifies the exact expected "
        "issue. Review the individual findings above for semantic accuracy."
    )
    print(
        "This is a small synthetic benchmark, not proof of production-grade "
        "review accuracy."
    )


if __name__ == "__main__":
    run_benchmark()
