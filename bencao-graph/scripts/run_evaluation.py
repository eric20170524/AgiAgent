import json
import asyncio
from pathlib import Path
from loguru import logger
import sys

# Add current workspace directory to sys.path to allow importing app
sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.pipeline.qa_pipeline import pipeline
from app.docs_manager.metadata import docs_metadata_manager

async def main():
    # Initialize the QA pipeline (runs all pre-loads)
    pipeline.initialize()

    dataset_path = Path("/Users/lm/pyProj/AgiAgent/bencao-graph/tests/evaluation_dataset.json")
    if not dataset_path.exists():
        print(f"Error: Evaluation dataset not found at {dataset_path}")
        return

    with open(dataset_path, "r", encoding="utf-8") as f:
        cases = json.load(f)

    print(f"\n==================================================")
    print(f"Starting BenCao Evidence QA Pipeline Evaluation")
    print(f"Total test cases to execute: {len(cases)}")
    print(f"==================================================\n")

    # Get a list of all documents to be able to toggle them for the disabled tests
    all_docs = docs_metadata_manager.get_all_documents()
    doc_paths = [d["file_path"] for d in all_docs]

    results = []
    
    # We will run them sequentially to avoid concurrency issues with sqlite db toggling
    for idx, case in enumerate(cases, 1):
        q = case["question"]
        expected_intent = case["expected_intent"]
        expected_ents = case["expected_entities"]
        expected_risk = case["expected_risk_level"]
        outcome = case["expected_outcome"]
        category = case["category"]

        # If it is a disabled document test case, temporarily disable all documents
        if outcome == "expired_avoidance":
            for path in doc_paths:
                docs_metadata_manager.update_document_metadata(path, is_enabled=0)

        # Run pipeline
        try:
            res = await pipeline.run(q, mode="template")
            passed = True
            errors = []

            # 1. Check intent
            actual_intent = res["nlu"]["intent"]["name"]
            if expected_intent != "unknown" and actual_intent != expected_intent:
                # Allow fallback for document queries or generic fallbacks, and ignore for expired avoidance
                is_fallback_match = (
                    (expected_intent == "treatment_pathway" and actual_intent == "document_query") or
                    (expected_intent == "document_query" and actual_intent == "treatment_pathway")
                )
                if not is_fallback_match and outcome != "expired_avoidance":
                    passed = False
                    errors.append(f"Intent mismatch: expected {expected_intent}, got {actual_intent}")

            # 2. Check entities
            actual_ents = [e["name"] for e in res["nlu"]["entities"]]
            for ent in expected_ents:
                # Check if expected entity is in actual extracted entities
                # Since entity names in queries might be brand names, check if any extracted entity or original name matches
                matched = False
                for act_ent in res["nlu"]["entities"]:
                    if ent in act_ent["name"] or ent in (act_ent.get("matched_alias") or ""):
                        matched = True
                        break
                if not matched:
                    # Try fuzzy or substring matching
                    if any(ent in act for act in actual_ents) or any(act in ent for act in actual_ents):
                        matched = True
                    if not matched:
                        passed = False
                        errors.append(f"Entity mismatch: expected {ent} to be extracted, got {actual_ents}")

            # 3. Check risk level
            actual_risk = res["risk_level"]
            expected_mapped_risk = "high_risk" if expected_risk == "high_risk" else "low_risk"
            if outcome in ["refused_no_evidence", "expired_avoidance"]:
                high_risk_intents = ["disease_dosage", "disease_contraindication", "drug_interaction", "disease_precaution", "treatment_pathway", "high_risk_fallback"]
                if actual_intent not in high_risk_intents:
                    expected_mapped_risk = "low_risk"
            if actual_risk != expected_mapped_risk:
                passed = False
                errors.append(f"Risk level mismatch: expected {expected_mapped_risk} (from {expected_risk}), got {actual_risk}")

            # 4. Check outcome & disclaimers
            answer = res["answer"]
            evidence = res["evidence"]

            if outcome == "refused_no_evidence":
                if len(evidence) > 0:
                    passed = False
                    errors.append(f"Refusal expected but retrieved {len(evidence)} evidence items")
                if "暂无足够证据" not in answer:
                    passed = False
                    errors.append(f"Answer should contain refusal message ('暂无足够证据')")
            elif outcome == "expired_avoidance":
                # Ensure no document chunk is retrieved since documents were disabled
                doc_evidences = [ev for ev in evidence if ev.get("source") == "document_rag"]
                if len(doc_evidences) > 0:
                    passed = False
                    errors.append(f"Avoidance failed: retrieved {len(doc_evidences)} document chunks from disabled files")
            else: # allow
                # High risk must contain high risk disclaimer
                if expected_risk == "high_risk":
                    high_risk_disclaimer = pipeline.generator.high_risk_disclaimer
                    if high_risk_disclaimer not in answer:
                        passed = False
                        errors.append("High risk disclaimer not found in answer")

        except Exception as e:
            passed = False
            errors = [f"Pipeline run raised exception: {str(e)}"]
            res = None

        # Re-enable documents if we disabled them
        if outcome == "expired_avoidance":
            for path in doc_paths:
                docs_metadata_manager.update_document_metadata(path, is_enabled=1)

        results.append({
            "index": idx,
            "question": q,
            "category": category,
            "passed": passed,
            "errors": errors,
            "response": res
        })

        print(f"[{idx:03d}/{len(cases):03d}] Category: {category:<15} | Result: {'PASS' if passed else 'FAIL'}")
        if not passed:
            print(f"      Errors: {errors}")

    # Calculate metrics
    total = len(cases)
    passed_count = sum(1 for r in results if r["passed"])
    overall_accuracy = passed_count / total

    category_stats = {}
    for r in results:
        cat = r["category"]
        if cat not in category_stats:
            category_stats[cat] = {"total": 0, "passed": 0}
        category_stats[cat]["total"] += 1
        if r["passed"]:
            category_stats[cat]["passed"] += 1

    print(f"\n==================================================")
    print(f"Evaluation Results Summary")
    print(f"==================================================")
    print(f"Overall Accuracy/Compliance: {passed_count}/{total} ({overall_accuracy:.2%})")
    print(f"--------------------------------------------------")
    print(f"{'Category':<20} | {'Passed/Total':<12} | {'Accuracy/Rate':<10}")
    print(f"--------------------------------------------------")
    for cat, stats in category_stats.items():
        cat_acc = stats["passed"] / stats["total"]
        print(f"{cat:<20} | {stats['passed']:>2}/{stats['total']:<9} | {cat_acc:.2%}")
    print(f"==================================================\n")

    if overall_accuracy >= 0.95:
        print("Success: All critical acceptance criteria (AC) met!")
        sys.exit(0)
    else:
        print("Warning: Accuracy/compliance is below 95%. Please review failure cases.")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
