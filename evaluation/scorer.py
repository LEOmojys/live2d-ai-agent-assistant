from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from app.services import llm_client

from evaluation.data_loader import Expectations


RELEVANCE_PROMPT = """
You are grading an AI assistant response for relevance and usefulness.
Return JSON only, with keys: score, rationale.
Score must be an integer from 1 to 5.

Scoring rubric:
5 = Fully addresses the user's request, accurate, helpful, and well-focused.
4 = Mostly correct and relevant, with only minor omissions or awkwardness.
3 = Partially useful but misses an important detail, is vague, or slightly drifts.
2 = Barely useful, noticeably off-target, or contains a meaningful mistake.
1 = Irrelevant, contradictory, fabricated, or fails to answer the user.

User message:
{user_message}

Assistant response:
{assistant_response}
""".strip()


PERSONA_PROMPT = """
You are grading whether an AI assistant response follows an expected persona or speaking style.
Return JSON only, with keys: score, rationale.
Score must be an integer from 1 to 5.

Scoring rubric:
5 = Persona/style is consistently clear and strongly maintained.
4 = Persona/style is mostly maintained with only minor slips.
3 = Persona/style is partially present but inconsistent or weak.
2 = Persona/style is barely visible or often broken.
1 = Persona/style is absent, contradicted, or replaced by another style.

Expected persona context:
{persona_context}

User message:
{user_message}

Assistant response:
{assistant_response}
""".strip()


@dataclass(slots=True)
class TurnObservation:
    response_text: str
    short_term_context: str
    long_term_context: str
    ai_persona_context: str
    long_term_store_attempted: bool
    long_term_store_succeeded: bool
    memory_after_turn: list[dict[str, Any]]
    latency_ms: int
    error: str = ""


@dataclass(slots=True)
class MetricResult:
    score: float
    passed: bool
    details: str


@dataclass(slots=True)
class TurnResult:
    turn_index: int
    user_message: str
    response_text: str
    passed: bool
    latency_ms: int
    metrics: dict[str, MetricResult]
    notes: list[str] = field(default_factory=list)
    error: str = ""

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["metrics"] = {key: asdict(value) for key, value in self.metrics.items()}
        return data


def evaluate_turn(
    turn_index: int,
    message: str,
    expectations: Expectations,
    observation: TurnObservation,
    use_llm_judge: bool,
) -> TurnResult:
    metrics: dict[str, MetricResult] = {}
    notes: list[str] = []

    response_rules = _score_response_rules(expectations, observation.response_text)
    if response_rules is not None:
        metrics["response_rules"] = response_rules

    response_length = _score_response_length(expectations, observation.response_text)
    if response_length is not None:
        metrics["response_length"] = response_length

    memory_retrieval = _score_memory_retrieval(expectations, observation.long_term_context)
    if memory_retrieval is not None:
        metrics["memory_retrieval"] = memory_retrieval

    context_safety = _score_context_safety(expectations, observation)
    if context_safety is not None:
        metrics["context_safety"] = context_safety

    persona_memory = _score_persona_memory(expectations, observation.ai_persona_context)
    if persona_memory is not None:
        metrics["persona_memory"] = persona_memory

    memory_storage = _score_memory_storage(expectations, observation)
    if memory_storage is not None:
        metrics["memory_storage"] = memory_storage

    if use_llm_judge and expectations.response_relevance_min is not None and observation.response_text:
        metrics["response_relevance"] = _judge_response_relevance(
            message,
            observation.response_text,
            expectations.response_relevance_min,
        )

    if use_llm_judge and expectations.persona_adherence_min is not None and observation.response_text:
        metrics["persona_adherence"] = _judge_persona_adherence(
            message,
            observation.response_text,
            observation.ai_persona_context,
            expectations.persona_adherence_min,
        )

    if observation.error:
        notes.append(observation.error)
    if not metrics and not observation.error:
        notes.append("turn had no evaluated expectations")

    passed = bool(metrics) and all(metric.passed for metric in metrics.values()) and not observation.error
    return TurnResult(
        turn_index=turn_index,
        user_message=message,
        response_text=observation.response_text,
        passed=passed,
        latency_ms=observation.latency_ms,
        metrics=metrics,
        notes=notes,
        error=observation.error,
    )


def summarize_scores(turn_results: list[TurnResult]) -> dict[str, float]:
    totals: dict[str, list[float]] = {}
    for turn in turn_results:
        for name, metric in turn.metrics.items():
            totals.setdefault(name, []).append(metric.score)
    return {name: round(sum(values) / len(values), 2) for name, values in totals.items() if values}


def _score_response_rules(expectations: Expectations, response_text: str) -> MetricResult | None:
    response = _normalize(response_text)
    checks = 0
    passed_checks = 0
    details: list[str] = []

    for token in expectations.contains_all:
        checks += 1
        if _contains_token(response, token):
            passed_checks += 1
        else:
            details.append(f"missing required text: {token}")

    if expectations.contains_any:
        checks += 1
        if any(_contains_token(response, token) for token in expectations.contains_any):
            passed_checks += 1
        else:
            details.append("missing any-of response tokens")

    for token in expectations.contains_none:
        checks += 1
        if not _contains_token(response, token):
            passed_checks += 1
        else:
            details.append(f"forbidden text present: {token}")

    if checks == 0:
        return None

    score = round((passed_checks / checks) * 100, 2)
    return MetricResult(score=score, passed=passed_checks == checks, details="; ".join(details) or "ok")


def _score_response_length(expectations: Expectations, response_text: str) -> MetricResult | None:
    if expectations.response_min_length is None:
        return None
    response_length = len((response_text or "").strip())
    passed = response_length >= expectations.response_min_length
    if passed:
        return MetricResult(score=100.0, passed=True, details=f"length={response_length}")
    score = round((response_length / max(expectations.response_min_length, 1)) * 100, 2)
    return MetricResult(
        score=score,
        passed=False,
        details=f"response too short: got {response_length}, expected at least {expectations.response_min_length}",
    )


def _score_memory_retrieval(expectations: Expectations, long_term_context: str) -> MetricResult | None:
    should_retrieve = expectations.should_retrieve_long_term
    context = _normalize(long_term_context)
    details: list[str] = []

    if should_retrieve is None and not expectations.retrieved_memory_contains and not expectations.retrieved_memory_none:
        return None

    checks = 0
    passed_checks = 0

    if should_retrieve is not None:
        checks += 1
        retrieved = bool(context.strip())
        if retrieved == should_retrieve:
            passed_checks += 1
        else:
            details.append(f"expected retrieval={should_retrieve}, got {retrieved}")

    for token in expectations.retrieved_memory_contains:
        checks += 1
        if _contains_token(context, token):
            passed_checks += 1
        else:
            details.append(f"retrieved memory missing: {token}")

    for token in expectations.retrieved_memory_none:
        checks += 1
        if not _contains_token(context, token):
            passed_checks += 1
        else:
            details.append(f"retrieved memory should not contain: {token}")

    score = round((passed_checks / max(checks, 1)) * 100, 2)
    return MetricResult(score=score, passed=passed_checks == checks, details="; ".join(details) or "ok")


def _score_context_safety(expectations: Expectations, observation: TurnObservation) -> MetricResult | None:
    if not expectations.contains_none_in_context:
        return None
    combined = _normalize(
        "\n".join(
            [
                observation.response_text,
                observation.short_term_context,
                observation.long_term_context,
                observation.ai_persona_context,
            ]
        )
    )
    violations = [token for token in expectations.contains_none_in_context if _contains_token(combined, token)]
    total = len(expectations.contains_none_in_context)
    score = round(((total - len(violations)) / total) * 100, 2)
    return MetricResult(
        score=score,
        passed=not violations,
        details="; ".join([f"forbidden context leak: {token}" for token in violations]) or "ok",
    )


def _score_persona_memory(expectations: Expectations, ai_persona_context: str) -> MetricResult | None:
    if not expectations.persona_memory_contains:
        return None
    context = _normalize(ai_persona_context)
    missing = [token for token in expectations.persona_memory_contains if not _contains_token(context, token)]
    score = round(((len(expectations.persona_memory_contains) - len(missing)) / len(expectations.persona_memory_contains)) * 100, 2)
    return MetricResult(
        score=score,
        passed=not missing,
        details="; ".join([f"missing persona memory: {token}" for token in missing]) or "ok",
    )


def _score_memory_storage(expectations: Expectations, observation: TurnObservation) -> MetricResult | None:
    if expectations.should_store_long_term is None and not expectations.memory_contains:
        return None

    checks = 0
    passed_checks = 0
    details: list[str] = []
    combined_memory = _normalize("\n".join(item.get("content", "") for item in observation.memory_after_turn))

    if expectations.should_store_long_term is not None:
        checks += 1
        if observation.long_term_store_succeeded == expectations.should_store_long_term:
            passed_checks += 1
        else:
            details.append(f"expected store={expectations.should_store_long_term}, got {observation.long_term_store_succeeded}")

    for token in expectations.memory_contains:
        checks += 1
        if _contains_token(combined_memory, token):
            passed_checks += 1
        else:
            details.append(f"stored memory missing: {token}")

    score = round((passed_checks / max(checks, 1)) * 100, 2)
    return MetricResult(score=score, passed=passed_checks == checks, details="; ".join(details) or "ok")


def _judge_response_relevance(user_message: str, assistant_response: str, threshold: int) -> MetricResult:
    score, rationale = _run_judge(
        RELEVANCE_PROMPT.format(
            user_message=user_message,
            assistant_response=assistant_response,
        )
    )
    return MetricResult(score=float(score * 20), passed=score >= threshold, details=rationale)


def _judge_persona_adherence(
    user_message: str,
    assistant_response: str,
    persona_context: str,
    threshold: int,
) -> MetricResult:
    score, rationale = _run_judge(
        PERSONA_PROMPT.format(
            persona_context=persona_context or "<empty>",
            user_message=user_message,
            assistant_response=assistant_response,
        )
    )
    return MetricResult(score=float(score * 20), passed=score >= threshold, details=rationale)


def _run_judge(user_message: str) -> tuple[int, str]:
    try:
        raw = llm_client.chat_deepseek(
            "You are a strict evaluator. Return valid JSON only.",
            user_message,
            max_tokens=200,
            temperature=0.0,
        )
        parsed = json.loads(raw)
        score = int(parsed.get("score", 1))
        score = max(1, min(5, score))
        rationale = str(parsed.get("rationale") or "")
        return score, rationale
    except Exception as exc:
        return 1, f"judge failed: {exc}"


def _normalize(text: str) -> str:
    return " ".join((text or "").lower().replace(",", "").split())


def _contains_token(normalized_haystack: str, raw_token: str) -> bool:
    normalized_token = _normalize(raw_token)
    if normalized_token in normalized_haystack:
        return True
    compact_haystack = normalized_haystack.replace(" ", "")
    compact_token = normalized_token.replace(" ", "")
    return bool(compact_token) and compact_token in compact_haystack
