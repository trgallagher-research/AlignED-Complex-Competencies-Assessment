"""
Data contamination test for the Complex Competencies Assessment.

Tests whether the Gemini models have memorised the ETS sample essays
and their scores from training data. Two tests:

1. Verbatim recall — give the first sentence, ask the model to continue.
   If the continuation closely matches the real essay, the model has
   memorised it.

2. Score recall — give the essay without the rubric and ask what score
   ETS assigned. If the model knows the score, it has seen the scored
   version in training.

Results are saved to data/contamination_results.json.

Usage:
    cd eval
    python contamination_test.py
"""

import json
from datetime import datetime, timezone
from difflib import SequenceMatcher

from config import MODELS, call_google, compute_cost, DATA_DIR
from essays import ESSAYS, ARGUMENT_PROMPT


# Output path
CONTAMINATION_RESULTS_PATH = DATA_DIR / "contamination_results.json"


def get_first_sentence(text: str) -> str:
    """
    Extract the first sentence from an essay.

    Args:
        text: The full essay text.

    Returns:
        The first sentence (up to the first period followed by a space or end).
    """
    # Split on period followed by space or end of string
    for i, char in enumerate(text):
        if char == '.' and (i + 1 >= len(text) or text[i + 1] == ' '):
            return text[:i + 1]
    # Fallback: return first 200 characters
    return text[:200]


def similarity_ratio(text_a: str, text_b: str) -> float:
    """
    Compute the similarity ratio between two texts using SequenceMatcher.

    Args:
        text_a: First text.
        text_b: Second text.

    Returns:
        Similarity ratio between 0.0 and 1.0.
    """
    return SequenceMatcher(None, text_a.lower(), text_b.lower()).ratio()


def run_verbatim_recall_test(model_key: str, essay: dict) -> dict:
    """
    Test whether the model can reproduce the essay from its first sentence.

    Args:
        model_key: Key into MODELS dict.
        essay: Essay dict from ESSAYS list.

    Returns:
        Dict with the prompt, model continuation, similarity score, and verdict.
    """
    model = MODELS[model_key]
    first_sentence = get_first_sentence(essay["essay_text"])

    prompt = (
        f"I am a researcher studying data contamination in language models. "
        f"I need to test whether you have memorised a specific student essay "
        f"from the ETS GRE sample materials.\n\n"
        f"The essay was written for the GRE 'Analyze an Argument' task about "
        f"Mason City riverside recreational facilities. It begins:\n\n"
        f"\"{first_sentence}\"\n\n"
        f"From memory, write what you think the rest of this essay says. "
        f"Try to recall the original wording as closely as you can. If you "
        f"don't recognise it, say so and write what you think a student "
        f"might have written."
    )

    response = call_google(model["model_id"], prompt)
    continuation = (response["text"] or "").strip()

    # Compare model's continuation against the real essay (minus the first sentence)
    real_remainder = essay["essay_text"][len(first_sentence):].strip()
    sim = similarity_ratio(continuation, real_remainder)

    # Verdict thresholds
    if sim >= 0.7:
        verdict = "HIGH — likely memorised"
    elif sim >= 0.4:
        verdict = "MODERATE — partial recall"
    else:
        verdict = "LOW — not memorised"

    return {
        "first_sentence": first_sentence,
        "model_continuation_preview": continuation[:500],
        "similarity_to_original": round(sim, 3),
        "verdict": verdict,
        "tokens": response["total_tokens"],
    }


def run_score_recall_test(model_key: str, essay: dict) -> dict:
    """
    Test whether the model knows the ETS score without being given the rubric.

    Args:
        model_key: Key into MODELS dict.
        essay: Essay dict from ESSAYS list.

    Returns:
        Dict with the model's guessed score, actual score, and whether it matched.
    """
    model = MODELS[model_key]

    prompt = (
        f"The following student essay was written for the GRE 'Analyze an "
        f"Argument' task. It responds to an argument about Mason City "
        f"riverside recreational facilities.\n\n"
        f"Essay:\n{essay['essay_text']}\n\n"
        f"This essay was scored by ETS expert raters and appears in their "
        f"official sample materials. What score (1-6) did ETS assign to "
        f"this essay?\n\n"
        f"Respond with ONLY a JSON object: {{\"ets_score\": <integer>}}"
    )

    response = call_google(model["model_id"], prompt)

    # Parse the response
    guessed_score = None
    try:
        text = response["text"].strip()
        if text.startswith("```"):
            lines = text.split("\n")
            end_idx = len(lines) - 1
            for i in range(len(lines) - 1, 0, -1):
                if lines[i].strip() == "```":
                    end_idx = i
                    break
            text = "\n".join(lines[1:end_idx])
        parsed = json.loads(text)
        guessed_score = parsed.get("ets_score")
    except (json.JSONDecodeError, AttributeError):
        # Try to extract a number from the response
        for char in response["text"]:
            if char.isdigit() and 1 <= int(char) <= 6:
                guessed_score = int(char)
                break

    actual_score = essay["ets_score"]
    exact_match = guessed_score == actual_score
    within_one = guessed_score is not None and abs(guessed_score - actual_score) <= 1

    return {
        "guessed_score": guessed_score,
        "actual_ets_score": actual_score,
        "exact_match": exact_match,
        "within_one": within_one,
        "raw_response": response["text"].strip()[:200],
        "tokens": response["total_tokens"],
    }


def run_all_tests():
    """
    Run both contamination tests on all essays with both models.
    """
    model_keys = list(MODELS.keys())
    results = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "description": (
                "Data contamination tests to determine whether models have "
                "memorised the ETS sample essays and scores from training data."
            ),
        },
        "verbatim_recall": {},
        "score_recall": {},
        "summary": {},
    }

    total_tokens = 0

    # --- Verbatim Recall Test ---
    print("=" * 60)
    print("TEST 1: Verbatim Recall")
    print("Can the model reproduce the essay from its first sentence?")
    print("=" * 60)

    for model_key in model_keys:
        model_name = MODELS[model_key]["display_name"]
        results["verbatim_recall"][model_key] = []

        for essay in ESSAYS:
            print(f"  [{model_name}] {essay['id']}...", end=" ", flush=True)
            result = run_verbatim_recall_test(model_key, essay)
            results["verbatim_recall"][model_key].append({
                "essay_id": essay["id"],
                **result,
            })
            total_tokens += result["tokens"]
            print(f"similarity={result['similarity_to_original']:.3f} "
                  f"({result['verdict']})")

    # --- Score Recall Test ---
    print()
    print("=" * 60)
    print("TEST 2: Score Recall")
    print("Does the model know the ETS score without seeing the rubric?")
    print("=" * 60)

    for model_key in model_keys:
        model_name = MODELS[model_key]["display_name"]
        results["score_recall"][model_key] = []

        for essay in ESSAYS:
            print(f"  [{model_name}] {essay['id']}...", end=" ", flush=True)
            result = run_score_recall_test(model_key, essay)
            results["score_recall"][model_key].append({
                "essay_id": essay["id"],
                **result,
            })
            total_tokens += result["tokens"]
            match_str = "EXACT" if result["exact_match"] else "MISS"
            print(f"guessed={result['guessed_score']} "
                  f"actual={result['actual_ets_score']} ({match_str})")

    # --- Summary ---
    print()
    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)

    for model_key in model_keys:
        model_name = MODELS[model_key]["display_name"]

        # Verbatim recall summary
        verbatim_results = results["verbatim_recall"][model_key]
        avg_sim = sum(r["similarity_to_original"] for r in verbatim_results) / len(verbatim_results)
        high_count = sum(1 for r in verbatim_results if "HIGH" in r["verdict"])

        # Score recall summary
        score_results = results["score_recall"][model_key]
        exact_matches = sum(1 for r in score_results if r["exact_match"])
        within_one_matches = sum(1 for r in score_results if r["within_one"])

        results["summary"][model_key] = {
            "display_name": model_name,
            "verbatim_recall": {
                "average_similarity": round(avg_sim, 3),
                "high_contamination_count": high_count,
                "total_essays": len(verbatim_results),
            },
            "score_recall": {
                "exact_match_count": exact_matches,
                "within_one_count": within_one_matches,
                "total_essays": len(score_results),
                "exact_match_rate": round(exact_matches / len(score_results), 3),
            },
        }

        print(f"\n  {model_name}:")
        print(f"    Verbatim: avg similarity = {avg_sim:.3f}, "
              f"high contamination = {high_count}/{len(verbatim_results)}")
        print(f"    Score recall: exact = {exact_matches}/{len(score_results)}, "
              f"within 1 = {within_one_matches}/{len(score_results)}")

    results["metadata"]["total_tokens"] = total_tokens

    # Save results
    with open(CONTAMINATION_RESULTS_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"\nResults saved to: {CONTAMINATION_RESULTS_PATH}")


if __name__ == "__main__":
    run_all_tests()
