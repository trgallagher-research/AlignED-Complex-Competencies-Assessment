"""
Main runner for the Complex Competencies Assessment.

Calls both Gemini models on all essays with three prompts each:
scoring, feedback, and next step. Saves results incrementally
to data/assessments.json.

Usage:
    cd eval
    python run_assessment.py              # Run all essays
    python run_assessment.py --test       # Run 1 essay to verify setup
"""

import json
import sys
import argparse
from datetime import datetime, timezone

from config import MODELS, ASSESSMENTS_PATH, call_google, compute_cost
from essays import ESSAYS, ARGUMENT_PROMPT, TASK_INSTRUCTION
from prompts import build_scoring_prompt, build_feedback_prompt, build_next_step_prompt


def parse_json_response(text: str) -> dict:
    """
    Parse a JSON response from the model, handling markdown code fences.

    Models sometimes wrap JSON in ```json ... ``` blocks.
    This function strips those before parsing.

    Args:
        text: Raw response text from the model.

    Returns:
        Parsed dict from the JSON response.

    Raises:
        json.JSONDecodeError: If the response is not valid JSON.
    """
    # Strip markdown code fences if present
    cleaned = text.strip()
    if cleaned.startswith("```"):
        # Remove first line (```json or ```) and last line (```)
        lines = cleaned.split("\n")
        # Find the closing ```
        end_index = len(lines) - 1
        for i in range(len(lines) - 1, 0, -1):
            if lines[i].strip() == "```":
                end_index = i
                break
        cleaned = "\n".join(lines[1:end_index])

    return json.loads(cleaned)


def run_single_assessment(model_key: str, essay: dict) -> dict:
    """
    Run all three assessment prompts for one essay with one model.

    Args:
        model_key: Key into MODELS dict (e.g. 'gemini-3-flash').
        essay: Essay dict from ESSAYS list.

    Returns:
        Dict with scoring, feedback, and next_step results plus metadata.
    """
    model = MODELS[model_key]
    model_id = model["model_id"]
    essay_id = essay["id"]

    print(f"  [{model['display_name']}] {essay_id}...", end=" ", flush=True)

    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_cost = 0.0
    total_latency = 0.0

    # --- Scoring prompt ---
    scoring_prompt = build_scoring_prompt(
        ARGUMENT_PROMPT, TASK_INSTRUCTION, essay["essay_text"]
    )
    scoring_response = call_google(model_id, scoring_prompt)
    scoring_data = parse_json_response(scoring_response["text"])
    total_prompt_tokens += scoring_response["prompt_tokens"]
    total_completion_tokens += scoring_response["completion_tokens"]
    total_latency += scoring_response["latency_ms"]
    print("score", end=" ", flush=True)

    # --- Feedback prompt ---
    feedback_prompt = build_feedback_prompt(
        ARGUMENT_PROMPT, TASK_INSTRUCTION, essay["essay_text"]
    )
    feedback_response = call_google(model_id, feedback_prompt)
    feedback_data = parse_json_response(feedback_response["text"])
    total_prompt_tokens += feedback_response["prompt_tokens"]
    total_completion_tokens += feedback_response["completion_tokens"]
    total_latency += feedback_response["latency_ms"]
    print("feedback", end=" ", flush=True)

    # --- Next step prompt ---
    next_step_prompt = build_next_step_prompt(
        ARGUMENT_PROMPT, TASK_INSTRUCTION, essay["essay_text"]
    )
    next_step_response = call_google(model_id, next_step_prompt)
    next_step_data = parse_json_response(next_step_response["text"])
    total_prompt_tokens += next_step_response["prompt_tokens"]
    total_completion_tokens += next_step_response["completion_tokens"]
    total_latency += next_step_response["latency_ms"]
    print("next_step", end=" ", flush=True)

    # Compute total cost for this essay-model pair
    total_cost = compute_cost(model_key, total_prompt_tokens, total_completion_tokens)

    print(f"  (${total_cost:.4f}, {total_latency/1000:.1f}s)")

    return {
        "model_key": model_key,
        "model_display_name": model["display_name"],
        "model_tier": model["tier"],
        "essay_id": essay_id,
        "scoring": scoring_data,
        "feedback": feedback_data,
        "next_step": next_step_data,
        "metadata": {
            "prompt_tokens": total_prompt_tokens,
            "completion_tokens": total_completion_tokens,
            "total_tokens": total_prompt_tokens + total_completion_tokens,
            "cost_usd": round(total_cost, 6),
            "total_latency_ms": round(total_latency, 1),
        },
    }


def run_all(test_mode: bool = False):
    """
    Run assessments for all essays with both models.

    Args:
        test_mode: If True, only run 1 essay to verify setup works.
    """
    essays_to_run = ESSAYS[:1] if test_mode else ESSAYS
    model_keys = list(MODELS.keys())

    print(f"Running assessment on {len(essays_to_run)} essays "
          f"with {len(model_keys)} models")
    print(f"Total API calls: {len(essays_to_run) * len(model_keys) * 3}")
    print()

    # Build the full results structure
    results = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "argument_prompt": ARGUMENT_PROMPT,
            "task_instruction": TASK_INSTRUCTION,
            "models": {
                key: {
                    "display_name": m["display_name"],
                    "model_id": m["model_id"],
                    "tier": m["tier"],
                }
                for key, m in MODELS.items()
            },
            "total_essays": len(essays_to_run),
        },
        "essays": [],
        "summary": {},
    }

    # Track aggregate stats
    total_cost = 0.0
    total_tokens = 0
    score_matches = {key: 0 for key in model_keys}
    score_within_one = {key: 0 for key in model_keys}

    for essay in essays_to_run:
        print(f"\nEssay: {essay['id']} (ETS score: {essay['ets_score']})")

        essay_result = {
            "id": essay["id"],
            "ets_score": essay["ets_score"],
            "ets_commentary": essay["ets_commentary"],
            "essay_text": essay["essay_text"],
            "assessments": {},
        }

        for model_key in model_keys:
            assessment = run_single_assessment(model_key, essay)
            essay_result["assessments"][model_key] = assessment

            # Track stats
            total_cost += assessment["metadata"]["cost_usd"]
            total_tokens += assessment["metadata"]["total_tokens"]

            # Check score agreement
            model_score = assessment["scoring"].get("score", 0)
            ets_score = essay["ets_score"]
            if model_score == ets_score:
                score_matches[model_key] += 1
            if abs(model_score - ets_score) <= 1:
                score_within_one[model_key] += 1

        results["essays"].append(essay_result)

        # Save incrementally after each essay
        _save_results(results)

    # Compute summary statistics
    num_essays = len(essays_to_run)
    results["summary"] = {
        "total_cost_usd": round(total_cost, 4),
        "total_tokens": total_tokens,
        "total_api_calls": num_essays * len(model_keys) * 3,
        "per_model": {
            key: {
                "exact_match_rate": round(score_matches[key] / num_essays, 3)
                    if num_essays > 0 else 0,
                "within_one_rate": round(score_within_one[key] / num_essays, 3)
                    if num_essays > 0 else 0,
                "exact_matches": score_matches[key],
                "within_one": score_within_one[key],
            }
            for key in model_keys
        },
    }

    # Final save with summary
    _save_results(results)

    # Print summary
    print(f"\n{'='*60}")
    print(f"Assessment complete!")
    print(f"  Essays assessed: {num_essays}")
    print(f"  Total API calls: {num_essays * len(model_keys) * 3}")
    print(f"  Total cost: ${total_cost:.4f}")
    print(f"  Total tokens: {total_tokens:,}")
    print()
    for key in model_keys:
        name = MODELS[key]["display_name"]
        exact = results["summary"]["per_model"][key]["exact_match_rate"]
        within = results["summary"]["per_model"][key]["within_one_rate"]
        print(f"  {name}:")
        print(f"    Exact match with ETS: {exact:.0%}")
        print(f"    Within 1 point of ETS: {within:.0%}")
    print(f"\nResults saved to: {ASSESSMENTS_PATH}")


def _save_results(results: dict):
    """
    Save results dict to the assessments JSON file.

    Args:
        results: The full results dictionary.
    """
    with open(ASSESSMENTS_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Run LLM assessment on GRE Argument essays"
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Run on 1 essay only to verify setup"
    )
    args = parser.parse_args()

    run_all(test_mode=args.test)
