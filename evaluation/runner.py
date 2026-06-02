from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from app.services import agent_service
from app.services import memory_service
from app.services import session_memory_service

from evaluation import isolation
from evaluation.data_loader import Dataset, Scenario, load_dataset
from evaluation.reporter import build_scenario_report, create_run_directory, print_summary, write_reports
from evaluation.scorer import TurnObservation, evaluate_turn


def main() -> int:
    args = parse_args()
    dataset = load_dataset(args.dataset)
    run_dir = create_run_directory(args.output_dir)

    try:
        scenario_reports = run_dataset(
            dataset=dataset,
            run_dir=run_dir,
            mode=args.mode,
            use_llm_judge=args.use_llm_judge,
        )
    finally:
        isolation.restore_memory_config()

    report_payload = write_reports(run_dir, args.dataset, args.mode, scenario_reports)
    print_summary(report_payload)
    return 0 if report_payload["summary"]["failed"] == 0 else 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate the chat and memory pipeline")
    parser.add_argument(
        "--dataset",
        default="evaluation/datasets/sample_scenarios.json",
        help="Path to the evaluation dataset JSON file",
    )
    parser.add_argument(
        "--output-dir",
        default="evaluation/output",
        help="Directory where reports will be written",
    )
    parser.add_argument(
        "--mode",
        choices=["stateless", "short-term", "full"],
        default="full",
        help="How much of the pipeline to exercise",
    )
    parser.add_argument(
        "--use-llm-judge",
        action="store_true",
        help="Use a second LLM call to score relevance and persona adherence",
    )
    return parser.parse_args()


def run_dataset(
    dataset: Dataset,
    run_dir: Path,
    mode: str,
    use_llm_judge: bool,
):
    """Run the dataset and return scenario reports.

    This function mutates global memory configuration when mode='full'.
    Callers outside main() must restore state with isolation.restore_memory_config().
    """
    needs_memory = mode in {"full"}
    if needs_memory:
        db_root = isolation.prepare_isolated_memory(run_dir, "dataset")
        print(f"Using isolated memory database: {db_root}")
        if not isolation.ensure_memory_ready():
            raise RuntimeError("Failed to initialize isolated memory service for evaluation")

    scenario_reports = []
    for scenario in dataset.scenarios:
        scenario_reports.append(run_scenario(scenario, mode=mode, use_llm_judge=use_llm_judge))
    return scenario_reports


def run_scenario(scenario: Scenario, mode: str, use_llm_judge: bool):
    if scenario.setup.clear_short_term:
        isolation.clear_short_term_state(scenario.setup.user_id, scenario.setup.session_id)
    if mode == "full" and scenario.setup.clear_long_term:
        isolation.clear_user_memories(scenario.setup.user_id)

    turn_results = []
    current_session_id = scenario.setup.session_id

    for index, turn in enumerate(scenario.turns, start=1):
        effective_user_id = turn.user_id_override or scenario.setup.user_id
        if turn.reset_session_before:
            current_session_id = f"{scenario.setup.session_id}_reset_{index}"
            isolation.clear_short_term_state(effective_user_id, current_session_id)

        observation = _run_turn(
            message=turn.content,
            user_id=effective_user_id,
            session_id=current_session_id,
            mode=mode,
        )
        turn_results.append(
            evaluate_turn(
                turn_index=index,
                message=turn.content,
                expectations=turn.expectations,
                observation=observation,
                use_llm_judge=use_llm_judge,
            )
        )

    return build_scenario_report(scenario, turn_results)


def _run_turn(message: str, user_id: str, session_id: str, mode: str) -> TurnObservation:
    short_term_context = ""
    long_term_context = ""
    ai_persona_context = ""
    long_term_store_attempted = False
    long_term_store_succeeded = False
    memory_after_turn = []
    start = time.perf_counter()

    try:
        if mode in {"short-term", "full"}:
            recent_messages = session_memory_service.get_recent_messages(user_id, session_id)
            short_term_context = session_memory_service.format_context(recent_messages)

        if mode == "full":
            ai_persona_context = memory_service.retrieve_ai_persona_context(user_id)
            long_term_context = memory_service.retrieve_long_term_context(message, user_id)
            has_any_long_term_memory = bool(memory_service.get_all_memories(user_id))
        else:
            has_any_long_term_memory = False

        response_text, _ = agent_service.run_agent(
            message,
            user_id=user_id,
            session_id=session_id,
            short_term_context=short_term_context,
            long_term_context=long_term_context,
            ai_persona_context=ai_persona_context,
            has_any_long_term_memory=has_any_long_term_memory,
        )
        response_text = (response_text or "").strip()

        if mode in {"short-term", "full"}:
            session_memory_service.add_turn(message, response_text, user_id, session_id)

        if mode == "full":
            long_term_store_attempted = memory_service.should_promote_to_long_term(message, response_text)
            long_term_store_succeeded = memory_service.promote_exchange_to_long_term(message, response_text, user_id)
            memory_after_turn = memory_service.get_all_memories(user_id)

        latency_ms = int((time.perf_counter() - start) * 1000)
        return TurnObservation(
            response_text=response_text,
            short_term_context=short_term_context,
            long_term_context=long_term_context,
            ai_persona_context=ai_persona_context,
            long_term_store_attempted=long_term_store_attempted,
            long_term_store_succeeded=long_term_store_succeeded,
            memory_after_turn=memory_after_turn,
            latency_ms=latency_ms,
        )
    except Exception as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        if mode == "full":
            try:
                memory_after_turn = memory_service.get_all_memories(user_id)
            except Exception:
                memory_after_turn = []
        return TurnObservation(
            response_text="",
            short_term_context=short_term_context,
            long_term_context=long_term_context,
            ai_persona_context=ai_persona_context,
            long_term_store_attempted=long_term_store_attempted,
            long_term_store_succeeded=long_term_store_succeeded,
            memory_after_turn=memory_after_turn,
            latency_ms=latency_ms,
            error=str(exc),
        )


if __name__ == "__main__":
    sys.exit(main())
