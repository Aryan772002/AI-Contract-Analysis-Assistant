"""Deterministic checks for citations and answer support in retrieved excerpts.

These checks flag review risks; lexical overlap is not semantic entailment and
must not be presented as a reliable hallucination detector.
"""

from __future__ import annotations

import re

_SENTENCE_RE = re.compile(
    r"(?<=[.!?])\s+(?![\[【]\s*page\s+\d+\s*[\]】])|\n+", re.IGNORECASE
)
_TOKEN_RE = re.compile(r"\b[a-z0-9]+(?:'[a-z0-9]+)?\b", re.IGNORECASE)
_CITATION_RE = re.compile(r"[\[【]\s*page\s+(\d+)\s*[\]】]", re.IGNORECASE)
_NUMBER_RE = re.compile(r"(?<!\w)\d+(?:\.\d+)?%?(?!\w)")
_STOP_WORDS = set("""a an and are as at be been being by can could did do does for from
had has have he her here hers him his how i if in into is it its may me might must
my no of on or our per shall she should that the their them then there these they
this those through to us was we were what when where which who will with would you
your""".split())
_NEGATIONS = {"not", "no", "never", "cannot", "without", "none", "prohibited", "forbidden"}


def _tokens(text: str) -> set[str]:
    return {
        token.casefold()
        for token in _TOKEN_RE.findall(_CITATION_RE.sub(" ", text))
        if token.casefold() not in _STOP_WORDS and len(token) > 1
    }


def _numbers(text: str) -> set[str]:
    return set(_NUMBER_RE.findall(_CITATION_RE.sub(" ", text)))


def _negated(text: str) -> bool:
    return any(token.casefold() in _NEGATIONS for token in _TOKEN_RE.findall(text))


def assess_answer_grounding(answer: str, sources: list[dict]) -> dict:
    """Check answer sentences against retrieved source excerpts.

    The checker verifies whether each sentence has a retrieved page citation,
    looks for lexical overlap with the cited excerpt, and flags changed numbers
    or a basic negation mismatch. It does not understand paraphrases or legal
    meaning, so every result is a review cue rather than a truth judgment.
    """
    source_pages = {int(source["page_number"]) for source in sources if "page_number" in source}
    claims = [sentence.strip() for sentence in _SENTENCE_RE.split(answer.strip()) if sentence.strip()]
    results: list[dict] = []

    for claim in claims:
        cited_pages = sorted({int(page) for page in _CITATION_RE.findall(claim)})
        if cited_pages:
            evidence_sources = [source for source in sources if int(source.get("page_number", -1)) in cited_pages]
        else:
            evidence_sources = sources
        evidence_text = " ".join(str(source.get("excerpt", "")) for source in evidence_sources)
        claim_terms = _tokens(claim)
        evidence_terms = _tokens(evidence_text)
        overlap = len(claim_terms & evidence_terms) / len(claim_terms) if claim_terms else 0.0
        missing_pages = sorted(set(cited_pages) - source_pages)
        claim_numbers = _numbers(claim)
        evidence_numbers = _numbers(evidence_text)
        number_mismatch = bool(claim_numbers and not claim_numbers.issubset(evidence_numbers))
        negation_conflict = bool(
            evidence_text and overlap >= 0.45 and _negated(claim) != _negated(evidence_text)
        )

        if not sources:
            verdict = "no_evidence"
            note = "No retrieved excerpts are available to check this sentence."
        elif missing_pages:
            verdict = "citation_not_retrieved"
            note = "The cited page was not among the excerpts retrieved for this answer."
        elif not cited_pages:
            verdict = "citation_missing"
            note = "No [Page N] citation was found; check the sentence against the source."
        elif negation_conflict:
            verdict = "possible_contradiction"
            note = "The closest excerpt differs on a basic negation signal; review the wording."
        elif number_mismatch:
            verdict = "detail_mismatch"
            note = "The sentence includes a number not found in its cited excerpts."
        elif overlap >= 0.55:
            verdict = "supported"
            note = "Most key terms also appear in the cited excerpts."
        elif overlap >= 0.25:
            verdict = "partially_supported"
            note = "Some key terms match, but the sentence may add or change details."
        else:
            verdict = "unsupported"
            note = "The cited excerpts share little vocabulary with this sentence."

        results.append({
            "claim": claim,
            "verdict": verdict,
            "coverage": round(overlap, 3),
            "cited_pages": cited_pages,
            "missing_pages": missing_pages,
            "note": note,
        })

    review_verdicts = {
        "citation_missing", "citation_not_retrieved", "possible_contradiction",
        "detail_mismatch", "partially_supported", "unsupported", "no_evidence",
    }
    unsupported_verdicts = {"possible_contradiction", "detail_mismatch", "unsupported"}
    if not results or not sources:
        status = "no_evidence"
    elif any(claim["verdict"] in unsupported_verdicts for claim in results):
        status = "unsupported"
    elif any(claim["verdict"] in review_verdicts for claim in results):
        status = "review"
    else:
        status = "grounded"

    supported_count = sum(claim["verdict"] == "supported" for claim in results)
    return {
        "status": status,
        "summary": f"{supported_count} of {len(results)} sentences passed the lexical support check.",
        "claims": results,
        "method": "Citation, number, negation, and word-overlap checks. Review the original page; this is not semantic verification.",
    }
