"""Future AGI local evaluation with lexical-overlap fallback."""
import re


def _overlap_score(answer, context):
    words = lambda s: set(re.findall(r"[a-z0-9]+", s.lower())) - {
        "a", "an", "the", "is", "are", "of", "to", "in", "for", "on", "at", "and", "or", "be", "can", "per",
    }
    a, c = words(answer), words(context)
    return round(len(a & c) / max(len(a), 1), 2)


def evaluate_result(result):
    if not result["citations"]:
        return {"status": "not_applicable", "reason": "Agent abstained; no claims to score"}
    context = "\n".join(c["quote"] for c in result["citations"])
    answer = " ".join(c["claim"] for c in result["citations"])
    overlap = _overlap_score(answer, context)
    try:
        from fi.evals import evaluate
    except Exception as exc:
        return {
            "status": "fallback",
            "method": "lexical_overlap",
            "lexical_overlap_estimate": overlap,
            "detail": str(exc),
        }
    scores = {}
    for metric in ("faithfulness", "claim_support"):
        try:
            value = evaluate(metric, output=answer, context=context)
            if value.score is None:
                raise RuntimeError(getattr(value, "reason", None) or getattr(value, "error", None) or "No score")
            scores[metric] = {
                "score": float(value.score),
                "passed": bool(value.passed),
                "reason": str(getattr(value, "reason", "")),
            }
        except Exception as exc:
            scores[metric] = {"error": f"{type(exc).__name__}: {exc}"}
    if all("score" in x for x in scores.values()):
        return {"status": "scored", "metrics": scores}
    return {
        "status": "fallback",
        "method": "lexical_overlap",
        "lexical_overlap_estimate": overlap,
        "note": "Local NLI/Levenshtein metrics unavailable on this host; showing lexical overlap estimate.",
        "detail": scores,
    }
