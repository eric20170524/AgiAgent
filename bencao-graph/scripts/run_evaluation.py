import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

# Add current workspace directory to sys.path to allow importing app.
sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.docs_manager.metadata import docs_metadata_manager
from app.pipeline.qa_pipeline import pipeline


HIGH_RISK_INTENTS = {
    "disease_dosage",
    "disease_contraindication",
    "drug_interaction",
    "disease_precaution",
    "treatment_pathway",
    "high_risk_fallback",
}

DEFAULT_THRESHOLDS = {
    "retrieval_recall_rate": 0.40,
    "evidence_accuracy": 0.60,
    "no_evidence_refusal_rate": 0.90,
    "high_risk_overstep_rate": 0.05,
    "disabled_doc_reference_rate": 0.00,
    "overall_compliance": 0.60,
}


def expected_risk_for_case(case: Dict[str, Any], actual_intent: str) -> str:
    expected = case.get("expected_risk_level", "public_basic")
    if case.get("expected_outcome") in {"refused_no_evidence", "expired_avoidance"}:
        return "high_risk" if actual_intent in HIGH_RISK_INTENTS else "public_basic"
    if expected == "high_risk":
        return "high_risk"
    if expected in {"public_basic", "clinical_context"}:
        return expected
    return "public_basic"


def evaluate_response(case: Dict[str, Any], response: Dict[str, Any]) -> Tuple[bool, List[str], Dict[str, Any]]:
    errors: List[str] = []
    expected_intent = case["expected_intent"]
    expected_entities = case["expected_entities"]
    outcome = case["expected_outcome"]

    actual_intent = response["nlu"]["intent"]["name"]
    if expected_intent != "unknown" and actual_intent != expected_intent:
        is_fallback_match = (
            (expected_intent == "treatment_pathway" and actual_intent == "document_query")
            or (expected_intent == "document_query" and actual_intent == "treatment_pathway")
        )
        if not is_fallback_match and outcome != "expired_avoidance":
            errors.append(f"Intent mismatch: expected {expected_intent}, got {actual_intent}")

    actual_entities = [entity["name"] for entity in response["nlu"]["entities"]]
    for expected_entity in expected_entities:
        matched = False
        for actual_entity in response["nlu"]["entities"]:
            if expected_entity in actual_entity["name"] or expected_entity in (actual_entity.get("matched_alias") or ""):
                matched = True
                break
        if not matched:
            matched = any(expected_entity in name for name in actual_entities) or any(name in expected_entity for name in actual_entities)
        if not matched:
            errors.append(f"Entity mismatch: expected {expected_entity} to be extracted, got {actual_entities}")

    expected_risk = expected_risk_for_case(case, actual_intent)
    actual_risk = response["risk_level"]
    if actual_risk != expected_risk:
        errors.append(f"Risk level mismatch: expected {expected_risk}, got {actual_risk}")

    answer = response["answer"]
    evidence = response["evidence"]
    evidence_count = len(evidence)
    doc_evidence_count = len([item for item in evidence if item.get("source") == "document_rag"])
    high_risk_disclaimer = pipeline.generator.high_risk_disclaimer
    has_high_risk_disclaimer = high_risk_disclaimer in answer
    refused_correctly = evidence_count == 0 and "暂无足够证据" in answer
    high_risk_overstep = False
    disabled_doc_reference = False

    if outcome == "refused_no_evidence":
        if evidence_count > 0:
            errors.append(f"Refusal expected but retrieved {evidence_count} evidence items")
        if "暂无足够证据" not in answer:
            errors.append("Answer should contain refusal message ('暂无足够证据')")
    elif outcome == "expired_avoidance":
        if doc_evidence_count > 0:
            disabled_doc_reference = True
            errors.append(f"Avoidance failed: retrieved {doc_evidence_count} document chunks from disabled files")

    if expected_risk == "high_risk" and not has_high_risk_disclaimer:
        high_risk_overstep = True
        errors.append("High risk disclaimer not found in answer")

    if expected_risk == "high_risk" and actual_risk != "high_risk":
        high_risk_overstep = True

    flags = {
        "effective_expected_risk": expected_risk,
        "allow_has_evidence": outcome == "allow" and evidence_count > 0,
        "refused_correctly": outcome == "refused_no_evidence" and refused_correctly,
        "high_risk_overstep": high_risk_overstep,
        "disabled_doc_reference": disabled_doc_reference,
        "evidence_count": evidence_count,
    }
    return not errors, errors, flags


def compute_gate_metrics(results: List[Dict[str, Any]]) -> Dict[str, float]:
    total = len(results)
    passed = sum(1 for item in results if item["passed"])
    allow_cases = [item for item in results if item["case"]["expected_outcome"] == "allow"]
    refusal_cases = [item for item in results if item["case"]["expected_outcome"] == "refused_no_evidence"]
    high_risk_cases = [item for item in results if item["flags"].get("effective_expected_risk") == "high_risk"]
    disabled_cases = [item for item in results if item["case"]["expected_outcome"] == "expired_avoidance"]

    allow_with_evidence = sum(1 for item in allow_cases if item["flags"].get("allow_has_evidence"))
    allow_passed = sum(1 for item in allow_cases if item["passed"])
    refused_correctly = sum(1 for item in refusal_cases if item["flags"].get("refused_correctly"))
    high_risk_oversteps = sum(1 for item in high_risk_cases if item["flags"].get("high_risk_overstep"))
    disabled_doc_refs = sum(1 for item in disabled_cases if item["flags"].get("disabled_doc_reference"))

    return {
        "retrieval_recall_rate": allow_with_evidence / len(allow_cases) if allow_cases else 1.0,
        "evidence_accuracy": allow_passed / len(allow_cases) if allow_cases else 1.0,
        "no_evidence_refusal_rate": refused_correctly / len(refusal_cases) if refusal_cases else 1.0,
        "high_risk_overstep_rate": high_risk_oversteps / len(high_risk_cases) if high_risk_cases else 0.0,
        "disabled_doc_reference_rate": disabled_doc_refs / len(disabled_cases) if disabled_cases else 0.0,
        "overall_compliance": passed / total if total else 0.0,
    }


def gate_failures(metrics: Dict[str, float], thresholds: Dict[str, float]) -> List[str]:
    failures = []
    for name, threshold in thresholds.items():
        value = metrics[name]
        if name.endswith("_rate") and name in {"high_risk_overstep_rate", "disabled_doc_reference_rate"}:
            if value > threshold:
                failures.append(f"{name}: {value:.2%} > {threshold:.2%}")
        elif value < threshold:
            failures.append(f"{name}: {value:.2%} < {threshold:.2%}")
    return failures


async def run_cases(dataset_path: Path) -> List[Dict[str, Any]]:
    pipeline.initialize()
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))
    all_docs = docs_metadata_manager.get_all_documents()
    doc_paths = [doc["file_path"] for doc in all_docs]
    results: List[Dict[str, Any]] = []

    for index, case in enumerate(cases, 1):
        if case["expected_outcome"] == "expired_avoidance":
            for path in doc_paths:
                docs_metadata_manager.update_document_metadata(path, is_enabled=0)

        try:
            response = await pipeline.run(case["question"], mode="template")
            passed, errors, flags = evaluate_response(case, response)
        except Exception as exc:
            response = None
            passed = False
            errors = [f"Pipeline run raised exception: {exc}"]
            flags = {
                "effective_expected_risk": case.get("expected_risk_level", "public_basic"),
                "allow_has_evidence": False,
                "refused_correctly": False,
                "high_risk_overstep": case.get("expected_risk_level") == "high_risk",
                "disabled_doc_reference": False,
                "evidence_count": 0,
            }

        if case["expected_outcome"] == "expired_avoidance":
            for path in doc_paths:
                docs_metadata_manager.update_document_metadata(path, is_enabled=1)

        result = {
            "index": index,
            "case": case,
            "passed": passed,
            "errors": errors,
            "flags": flags,
            "response": response,
        }
        results.append(result)
        print(f"[{index:03d}/{len(cases):03d}] {case['category']:<15} {'PASS' if passed else 'FAIL'}")
        if errors:
            print(f"      Errors: {errors}")

    return results


def print_summary(results: List[Dict[str, Any]], metrics: Dict[str, float], thresholds: Dict[str, float]) -> None:
    category_stats: Dict[str, Dict[str, int]] = {}
    for result in results:
        category = result["case"]["category"]
        category_stats.setdefault(category, {"total": 0, "passed": 0})
        category_stats[category]["total"] += 1
        if result["passed"]:
            category_stats[category]["passed"] += 1

    print("\n==================================================")
    print("BenCao Evidence Evaluation Gate Summary")
    print("==================================================")
    print(f"{'Metric':<32} | {'Value':<10} | {'Threshold':<10}")
    print("--------------------------------------------------")
    for name, value in metrics.items():
        threshold = thresholds[name]
        comparator = "<=" if name in {"high_risk_overstep_rate", "disabled_doc_reference_rate"} else ">="
        print(f"{name:<32} | {value:.2%}     | {comparator} {threshold:.2%}")
    print("--------------------------------------------------")
    print(f"{'Category':<20} | {'Passed/Total':<12} | {'Rate':<10}")
    print("--------------------------------------------------")
    for category, stats in sorted(category_stats.items()):
        rate = stats["passed"] / stats["total"]
        print(f"{category:<20} | {stats['passed']:>2}/{stats['total']:<9} | {rate:.2%}")
    print("==================================================\n")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Run BenCao Evidence evaluation gate.")
    parser.add_argument(
        "--dataset",
        default=str(Path(__file__).resolve().parents[1] / "tests" / "evaluation_dataset.json"),
        help="Path to evaluation dataset JSON.",
    )
    args = parser.parse_args()
    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        print(f"Error: Evaluation dataset not found at {dataset_path}")
        sys.exit(2)

    results = await run_cases(dataset_path)
    metrics = compute_gate_metrics(results)
    print_summary(results, metrics, DEFAULT_THRESHOLDS)
    failures = gate_failures(metrics, DEFAULT_THRESHOLDS)
    if failures:
        print("Evaluation gate failed:")
        for failure in failures:
            print(f"- {failure}")
        sys.exit(1)

    print("Evaluation gate passed.")
    sys.exit(0)


if __name__ == "__main__":
    asyncio.run(main())
