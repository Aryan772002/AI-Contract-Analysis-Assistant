"""Evaluate retrieval and citation-grounding checks on fictional contract data."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from contract_assistant.groundedness import assess_answer_grounding
from contract_assistant.ingest import load_pdf
from contract_assistant.retrieval import retrieve_chunks
from contract_assistant.semantic_retrieval import retrieve_semantic_chunks


def evaluate_retrieval(cases: list[dict], chunks: list, *, semantic: bool, top_k: int = 3) -> dict:
    """Compute page-level Recall@1, Recall@k, and MRR on the authored cases."""
    hits_at_1 = 0
    hits_at_k = 0
    reciprocal_ranks = []
    rows = []
    retrieval_methods = set()

    for case in cases:
        if semantic:
            matches, method = retrieve_semantic_chunks(case["question"], chunks, top_k=top_k)
        else:
            matches = retrieve_chunks(case["question"], chunks, top_k=top_k)
            method = "tfidf"
        retrieval_methods.add(method)
        pages = [chunk.page_number for chunk, _score in matches]
        relevant = set(case["relevant_pages"])
        rank = next((index for index, page in enumerate(pages, start=1) if page in relevant), None)
        hit_at_1 = bool(pages and pages[0] in relevant)
        hit_at_k = rank is not None
        hits_at_1 += int(hit_at_1)
        hits_at_k += int(hit_at_k)
        reciprocal_ranks.append(1 / rank if rank else 0.0)
        rows.append({
            "question": case["question"],
            "relevant_pages": sorted(relevant),
            "retrieved_pages": pages,
            "hit_at_1": hit_at_1,
            "hit_at_k": hit_at_k,
            "reciprocal_rank": 1 / rank if rank else 0.0,
            "method": method,
        })

    count = len(cases) or 1
    return {
        "cases": len(cases),
        "top_k": top_k,
        "recall_at_1": hits_at_1 / count,
        f"recall_at_{top_k}": hits_at_k / count,
        "mrr": sum(reciprocal_ranks) / count,
        "methods": sorted(retrieval_methods),
        "details": rows,
        "note": "Page-level results on six hand-written questions and one fictional contract; not a production benchmark.",
    }


def evaluate_grounding(cases: list[dict]) -> dict:
    """Compare grounding-check labels with expected outcomes from authored cases."""
    details = []
    correct = 0
    for case in cases:
        result = assess_answer_grounding(case["answer"], case["sources"])
        actual = result["claims"][0]["verdict"] if result["claims"] else "no_evidence"
        passed = actual == case["expected"]
        correct += int(passed)
        details.append({
            "name": case["name"],
            "expected": case["expected"],
            "actual": actual,
            "coverage": result["claims"][0]["coverage"] if result["claims"] else 0.0,
            "passed": passed,
        })
    count = len(cases) or 1
    return {"cases": len(cases), "matched_expectations": correct, "agreement": correct / count, "details": details}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    retrieval = parser.add_mutually_exclusive_group()
    retrieval.add_argument(
        "--semantic", dest="semantic", action="store_true", default=True,
        help="evaluate sentence embeddings + Chroma (default; reports lexical fallback if unavailable)",
    )
    retrieval.add_argument(
        "--tfidf", dest="semantic", action="store_false",
        help="evaluate the lexical baseline instead of vector search",
    )
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args()

    evaluation_path = PROJECT_ROOT / "data" / "rag_evaluation.json"
    corpus_path = PROJECT_ROOT / "data" / "sample_contract.pdf"
    if not corpus_path.is_file():
        parser.error("data/sample_contract.pdf is missing; run scripts/create_sample_contract.py first")
    evaluation_data = json.loads(evaluation_path.read_text(encoding="utf-8"))
    chunks = load_pdf(corpus_path, chunk_size=320, overlap=60)
    report = {
        "corpus": corpus_path.name,
        "chunk_count": len(chunks),
        "retrieval": evaluate_retrieval(
            evaluation_data["retrieval_cases"], chunks, semantic=args.semantic
        ),
        "grounding": evaluate_grounding(evaluation_data["grounding_cases"]),
    }

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    retrieval = report["retrieval"]
    grounding = report["grounding"]
    print("Contract RAG evaluation (fictional sample data)")
    print(f"Corpus: {report['corpus']} · {report['chunk_count']} chunks · method: {', '.join(retrieval['methods'])}")
    print(f"Retrieval: Recall@1 {retrieval['recall_at_1']:.1%} · Recall@3 {retrieval['recall_at_3']:.1%} · MRR {retrieval['mrr']:.3f}")
    for row in retrieval["details"]:
        marker = "hit" if row["hit_at_k"] else "miss"
        print(f"  {marker:<4} {row['question']} → pages {row['retrieved_pages']}")
    print(f"Grounding checks: {grounding['matched_expectations']}/{grounding['cases']} expected labels matched")
    for row in grounding["details"]:
        marker = "ok" if row["passed"] else "review"
        print(f"  {marker:<6} {row['name']}: expected {row['expected']}, got {row['actual']}")
    print(retrieval["note"])
    return 0 if grounding["matched_expectations"] == grounding["cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
