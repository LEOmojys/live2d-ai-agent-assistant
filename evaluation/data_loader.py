from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class Expectations:
    contains_all: list[str] = field(default_factory=list)
    contains_any: list[str] = field(default_factory=list)
    contains_none: list[str] = field(default_factory=list)
    contains_none_in_context: list[str] = field(default_factory=list)
    memory_contains: list[str] = field(default_factory=list)
    retrieved_memory_contains: list[str] = field(default_factory=list)
    retrieved_memory_none: list[str] = field(default_factory=list)
    persona_memory_contains: list[str] = field(default_factory=list)
    response_min_length: int | None = None
    response_relevance_min: int | None = None
    persona_adherence_min: int | None = None
    should_store_long_term: bool | None = None
    should_retrieve_long_term: bool | None = None
    notes: str = ""


@dataclass(slots=True)
class Turn:
    role: str
    content: str
    expectations: Expectations = field(default_factory=Expectations)
    reset_session_before: bool = False
    user_id_override: str = ""


@dataclass(slots=True)
class ScenarioSetup:
    user_id: str
    session_id: str
    clear_short_term: bool = True
    clear_long_term: bool = True


@dataclass(slots=True)
class Scenario:
    id: str
    name: str
    category: str
    description: str
    setup: ScenarioSetup
    turns: list[Turn]


@dataclass(slots=True)
class Dataset:
    version: str
    scenarios: list[Scenario]


def load_dataset(dataset_path: str | Path) -> Dataset:
    path = Path(dataset_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    version = str(payload.get("version") or "1.0")
    raw_scenarios = payload.get("scenarios")
    if not isinstance(raw_scenarios, list) or not raw_scenarios:
        raise ValueError("Dataset must include a non-empty 'scenarios' list")

    scenarios = [_parse_scenario(item) for item in raw_scenarios]
    scenario_ids = [scenario.id for scenario in scenarios]
    if len(scenario_ids) != len(set(scenario_ids)):
        raise ValueError("Scenario ids must be unique")
    return Dataset(version=version, scenarios=scenarios)


def _parse_scenario(item: dict[str, Any]) -> Scenario:
    scenario_id = _require_non_empty_string(item, "id")
    name = _require_non_empty_string(item, "name")
    category = _require_non_empty_string(item, "category")
    description = str(item.get("description") or "").strip()
    raw_setup = item.get("setup")
    if not isinstance(raw_setup, dict):
        raise ValueError(f"Scenario '{scenario_id}' is missing a valid setup object")
    setup = ScenarioSetup(
        user_id=_require_non_empty_string(raw_setup, "user_id"),
        session_id=_require_non_empty_string(raw_setup, "session_id"),
        clear_short_term=bool(raw_setup.get("clear_short_term", True)),
        clear_long_term=bool(raw_setup.get("clear_long_term", True)),
    )

    raw_turns = item.get("turns")
    if not isinstance(raw_turns, list) or not raw_turns:
        raise ValueError(f"Scenario '{scenario_id}' must include a non-empty turns list")
    turns = [_parse_turn(scenario_id, turn) for turn in raw_turns]
    return Scenario(
        id=scenario_id,
        name=name,
        category=category,
        description=description,
        setup=setup,
        turns=turns,
    )


def _parse_turn(scenario_id: str, item: dict[str, Any]) -> Turn:
    role = _require_non_empty_string(item, "role")
    if role != "user":
        raise ValueError(f"Scenario '{scenario_id}' only supports user turns in the runner")
    content = _require_non_empty_string(item, "content")
    raw_expectations = item.get("expectations") or {}
    if not isinstance(raw_expectations, dict):
        raise ValueError(f"Scenario '{scenario_id}' has invalid expectations payload")
    expectations = Expectations(
        contains_all=_string_list(raw_expectations.get("contains_all")),
        contains_any=_string_list(raw_expectations.get("contains_any")),
        contains_none=_string_list(raw_expectations.get("contains_none")),
        contains_none_in_context=_string_list(raw_expectations.get("contains_none_in_context")),
        memory_contains=_string_list(raw_expectations.get("memory_contains")),
        retrieved_memory_contains=_string_list(raw_expectations.get("retrieved_memory_contains")),
        retrieved_memory_none=_string_list(raw_expectations.get("retrieved_memory_none")),
        persona_memory_contains=_string_list(raw_expectations.get("persona_memory_contains")),
        response_min_length=_optional_int(raw_expectations.get("response_min_length")),
        response_relevance_min=_optional_score(raw_expectations.get("response_relevance_min")),
        persona_adherence_min=_optional_score(raw_expectations.get("persona_adherence_min")),
        should_store_long_term=_optional_bool(raw_expectations.get("should_store_long_term")),
        should_retrieve_long_term=_optional_bool(raw_expectations.get("should_retrieve_long_term")),
        notes=str(raw_expectations.get("notes") or "").strip(),
    )
    return Turn(
        role=role,
        content=content,
        expectations=expectations,
        reset_session_before=bool(item.get("reset_session_before", False)),
        user_id_override=str(item.get("user_id_override") or "").strip(),
    )


def _require_non_empty_string(item: dict[str, Any], key: str) -> str:
    value = str(item.get(key) or "").strip()
    if not value:
        raise ValueError(f"Missing required non-empty field '{key}'")
    return value


def _string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("Expected a list of strings")
    output: list[str] = []
    for item in value:
        text = str(item or "").strip()
        if text:
            output.append(text)
    return output


def _optional_score(value: Any) -> int | None:
    if value is None:
        return None
    score = int(value)
    if score < 1 or score > 5:
        raise ValueError("Judge thresholds must be between 1 and 5")
    return score


def _optional_bool(value: Any) -> bool | None:
    if value is None:
        return None
    return bool(value)


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    number = int(value)
    if number < 0:
        raise ValueError("Expected a non-negative integer")
    return number
