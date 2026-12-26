"""Future AGI local evaluation with explicit failure reporting."""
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
    try:
        from fi.evals import evaluate
    except Exception as exc:
        return {
            "status": "error",
            "reason": f"Future AGI evaluator unavailable: {exc}",
            "lexical_overlap_estimate": _overlap_score(answer, context),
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
    all_ok = all("score" in x for x in scores.values())
    out = {"status": "scored" if all_ok else "partial_error", "metrics": scores}
    if not all_ok:
        out["note"] = "Local Future AGI metrics failed to load in this environment (e.g. OS policy blocking native DLLs)."
        out["lexical_overlap_estimate"] = _overlap_score(answer, context)
    return out
