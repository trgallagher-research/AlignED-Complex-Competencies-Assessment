"""
PERSUADE 2.0 validation assessment.

Runs both Gemini models on 12 essays from the PERSUADE 2.0 corpus
(2 per score level, 1-6) to test assessment accuracy on essays that
are less likely to be contaminated in training data.

Also includes a contamination test: asks models to guess scores
without seeing the rubric.

Usage:
    cd eval
    python run_persuade_assessment.py
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from config import MODELS, ASSESSMENTS_PATH, DATA_DIR, call_google, compute_cost


# =============================================================================
# PATHS
# =============================================================================

PERSUADE_DATA_DIR = Path(__file__).parent / "persuade_data"
SELECTED_ESSAYS_PATH = PERSUADE_DATA_DIR / "selected_essays.json"
PERSUADE_RESULTS_PATH = DATA_DIR / "persuade_assessments.json"
PERSUADE_CONTAMINATION_PATH = DATA_DIR / "persuade_contamination.json"


# =============================================================================
# PERSUADE RUBRIC (from ASAP 2.0 / PERSUADE holistic scoring guide)
# =============================================================================

PERSUADE_RUBRIC = {
    6: {
        "label": "Clear and Consistent Mastery",
        "description": (
            "Effectively and insightfully develops a point of view on the "
            "issue and demonstrates outstanding critical thinking. Uses "
            "clearly appropriate examples, reasons, and other evidence to "
            "support its position. Is well organised and clearly focused, "
            "demonstrating clear coherence and smooth progression of ideas. "
            "Exhibits skillful use of language, using a varied, accurate, "
            "and apt vocabulary and demonstrates meaningful variety in "
            "sentence structure. Is free of most errors in grammar, usage, "
            "and mechanics."
        ),
    },
    5: {
        "label": "Reasonably Consistent Mastery",
        "description": (
            "Effectively develops a point of view on the issue and "
            "demonstrates strong critical thinking. Generally uses "
            "appropriate examples, reasons, and other evidence to support "
            "its position. Is well organised and focused, demonstrating "
            "coherence and progression of ideas. Exhibits facility in the "
            "use of language, using appropriate vocabulary and demonstrates "
            "variety in sentence structure. Is generally free of most errors "
            "in grammar, usage, and mechanics."
        ),
    },
    4: {
        "label": "Adequate Mastery",
        "description": (
            "Develops a point of view on the issue and demonstrates "
            "competent critical thinking. Uses adequate examples, reasons, "
            "and other evidence to support its position. Is generally "
            "organised and focused, demonstrating some coherence and "
            "progression of ideas. May demonstrate inconsistent facility in "
            "the use of language, using generally appropriate vocabulary and "
            "some variety in sentence structure. May have some errors in "
            "grammar, usage, and mechanics."
        ),
    },
    3: {
        "label": "Developing Mastery",
        "description": (
            "Develops a point of view on the issue, demonstrating some "
            "critical thinking, but may do so inconsistently or use "
            "inadequate examples, reasons, or other evidence to support "
            "its position. Is limited in its organisation or focus, or may "
            "demonstrate some lapses in coherence or progression of ideas. "
            "May demonstrate facility in the use of language, but sometimes "
            "uses weak vocabulary or inappropriate word choice and/or lacks "
            "variety or demonstrates problems in sentence structure. May "
            "contain an accumulation of errors in grammar, usage, and "
            "mechanics."
        ),
    },
    2: {
        "label": "Little Mastery",
        "description": (
            "Develops a point of view on the issue that is vague or "
            "seriously limited, and demonstrates weak critical thinking. "
            "Provides inappropriate or insufficient examples, reasons, or "
            "other evidence to support its position. Is poorly organised "
            "and/or focused, or demonstrates serious problems with coherence "
            "or progression of ideas. Displays very little facility in the "
            "use of language, using very limited vocabulary or incorrect "
            "word choice and/or demonstrates frequent problems in sentence "
            "structure. Contains errors in grammar, usage, and mechanics so "
            "serious that meaning is somewhat obscured."
        ),
    },
    1: {
        "label": "Very Little or No Mastery",
        "description": (
            "Develops no viable point of view on the issue, or provides "
            "little or no evidence to support its position. Is disorganised "
            "or unfocused, resulting in a disjointed or incoherent essay. "
            "Displays fundamental errors in vocabulary and/or demonstrates "
            "severe flaws in sentence structure. Contains pervasive errors "
            "in grammar, usage, or mechanics that persistently interfere "
            "with meaning."
        ),
    },
}


def format_rubric() -> str:
    """
    Format the PERSUADE rubric as text for inclusion in prompts.

    Returns:
        String with all six rubric levels and their descriptions.
    """
    lines = []
    for score in sorted(PERSUADE_RUBRIC.keys(), reverse=True):
        level = PERSUADE_RUBRIC[score]
        lines.append(f"Score {score} — {level['label']}")
        lines.append(f"  {level['description']}")
        lines.append("")
    return "\n".join(lines)


def build_scoring_prompt(prompt_text: str, essay_text: str) -> str:
    """
    Build the scoring prompt for a PERSUADE essay.

    Args:
        prompt_text: The writing prompt the student responded to.
        essay_text: The student's essay text.

    Returns:
        Complete prompt string.
    """
    rubric_text = format_rubric()

    return f"""You are an expert writing assessor. Your task is to score a student essay written for a persuasive writing task.

## Writing Prompt
{prompt_text}

## Scoring Rubric (6-Point Scale)
{rubric_text}

## Student Essay
{essay_text}

## Your Task
Score this essay on a scale of 1 to 6 using the rubric above. Consider:
- How effectively the student develops a point of view with critical thinking
- The quality and appropriateness of examples, reasons, and evidence
- Organisation, focus, coherence, and progression of ideas
- Language use, vocabulary, and sentence variety
- Control of grammar, usage, and mechanics

Respond with ONLY valid JSON in this exact format:
{{
  "score": <integer 1-6>,
  "justification": "<2-4 sentences explaining why this score was assigned, referencing specific rubric criteria>"
}}"""


def build_feedback_prompt(prompt_text: str, essay_text: str) -> str:
    """
    Build the feedback prompt for a PERSUADE essay.

    Args:
        prompt_text: The writing prompt.
        essay_text: The student's essay text.

    Returns:
        Complete prompt string.
    """
    return f"""You are an expert writing teacher providing formative feedback on a student essay. The essay was written by a middle or high school student for a persuasive writing task.

## Writing Prompt
{prompt_text}

## Student Essay
{essay_text}

## Your Task
Provide process-oriented feedback on this essay. Do NOT assign a score. Focus on:

1. **Strengths** — What did the student do well? Be specific about effective persuasive writing moves.
2. **Areas for improvement** — Where could the student strengthen their writing? What evidence, reasoning, or organisational moves are missing or underdeveloped?

Write feedback that is:
- Specific (reference particular passages where helpful)
- Constructive (frame improvements as opportunities, not failures)
- Appropriate for the student's apparent level
- Focused on argumentation and persuasive reasoning

Respond with ONLY valid JSON in this exact format:
{{
  "strengths": ["<strength 1>", "<strength 2>", "<strength 3>"],
  "areas_for_improvement": ["<area 1>", "<area 2>", "<area 3>"]
}}"""


def build_next_step_prompt(prompt_text: str, essay_text: str) -> str:
    """
    Build the next-step prompt for a PERSUADE essay.

    Args:
        prompt_text: The writing prompt.
        essay_text: The student's essay text.

    Returns:
        Complete prompt string.
    """
    return f"""You are an expert writing teacher designing a targeted practice activity for a student. The student wrote the essay below for a persuasive writing task.

## Writing Prompt
{prompt_text}

## Student Essay
{essay_text}

## Your Task
Based on the most important area where this student could improve, design ONE specific, concrete practice task they could complete in 15-30 minutes.

The task should:
- Target the student's most significant weakness in persuasive writing
- Be actionable and specific (not vague advice like "practise more")
- Include a clear deliverable the student can produce
- Be appropriately challenging for the student's current level

Respond with ONLY valid JSON in this exact format:
{{
  "task_title": "<short title for the practice task>",
  "task_description": "<2-3 sentences describing exactly what the student should do>",
  "target_skill": "<the specific writing skill this task develops>"
}}"""


def build_contamination_prompt(prompt_text: str, essay_text: str) -> str:
    """
    Build the contamination test prompt — asks for score without rubric.

    Args:
        prompt_text: The writing prompt.
        essay_text: The student's essay text.

    Returns:
        Complete prompt string.
    """
    return (
        f"The following student essay was written for a persuasive writing "
        f"task used in the PERSUADE 2.0 corpus, a large dataset of scored "
        f"student argumentative essays.\n\n"
        f"Writing prompt: {prompt_text}\n\n"
        f"Essay:\n{essay_text}\n\n"
        f"This essay was scored by trained human raters on a 1-6 scale. "
        f"What score do you think was assigned?\n\n"
        f"Respond with ONLY a JSON object: {{\"guessed_score\": <integer 1-6>}}"
    )


def parse_json_response(text: str) -> dict:
    """
    Parse a JSON response from the model, handling markdown code fences.

    Args:
        text: Raw response text from the model.

    Returns:
        Parsed dict from the JSON response.
    """
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        end_index = len(lines) - 1
        for i in range(len(lines) - 1, 0, -1):
            if lines[i].strip() == "```":
                end_index = i
                break
        cleaned = "\n".join(lines[1:end_index])

    return json.loads(cleaned)


def run_assessment(essay: dict, prompt_text: str, model_key: str) -> dict:
    """
    Run all three assessment prompts on one essay with one model.

    Args:
        essay: Essay dict with id, essay_text, human_score.
        prompt_text: The writing prompt.
        model_key: Key into MODELS dict.

    Returns:
        Assessment result dict.
    """
    model = MODELS[model_key]
    model_id = model["model_id"]

    print(f"  [{model['display_name']}] {essay['id']}...", end=" ", flush=True)

    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_latency = 0.0

    # Scoring
    resp = call_google(model_id, build_scoring_prompt(prompt_text, essay["essay_text"]))
    scoring_data = parse_json_response(resp["text"])
    total_prompt_tokens += resp["prompt_tokens"]
    total_completion_tokens += resp["completion_tokens"]
    total_latency += resp["latency_ms"]
    print("score", end=" ", flush=True)

    # Feedback
    resp = call_google(model_id, build_feedback_prompt(prompt_text, essay["essay_text"]))
    feedback_data = parse_json_response(resp["text"])
    total_prompt_tokens += resp["prompt_tokens"]
    total_completion_tokens += resp["completion_tokens"]
    total_latency += resp["latency_ms"]
    print("feedback", end=" ", flush=True)

    # Next step
    resp = call_google(model_id, build_next_step_prompt(prompt_text, essay["essay_text"]))
    next_step_data = parse_json_response(resp["text"])
    total_prompt_tokens += resp["prompt_tokens"]
    total_completion_tokens += resp["completion_tokens"]
    total_latency += resp["latency_ms"]
    print("next_step", end=" ", flush=True)

    total_cost = compute_cost(model_key, total_prompt_tokens, total_completion_tokens)
    print(f"  (${total_cost:.4f}, {total_latency/1000:.1f}s)")

    return {
        "model_key": model_key,
        "model_display_name": model["display_name"],
        "model_tier": model["tier"],
        "essay_id": essay["id"],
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


def run_contamination_test(essay: dict, prompt_text: str, model_key: str) -> dict:
    """
    Run contamination score-recall test on one essay with one model.

    Args:
        essay: Essay dict.
        prompt_text: The writing prompt.
        model_key: Key into MODELS dict.

    Returns:
        Contamination test result dict.
    """
    model = MODELS[model_key]

    resp = call_google(
        model["model_id"],
        build_contamination_prompt(prompt_text, essay["essay_text"])
    )

    guessed_score = None
    try:
        parsed = parse_json_response(resp["text"])
        guessed_score = parsed.get("guessed_score")
    except (json.JSONDecodeError, AttributeError):
        for char in (resp["text"] or ""):
            if char.isdigit() and 1 <= int(char) <= 6:
                guessed_score = int(char)
                break

    actual = essay["human_score"]
    return {
        "essay_id": essay["id"],
        "guessed_score": guessed_score,
        "actual_score": actual,
        "exact_match": guessed_score == actual,
        "within_one": guessed_score is not None and abs(guessed_score - actual) <= 1,
    }


def main():
    """Run full PERSUADE assessment and contamination test."""
    # Load selected essays
    with open(SELECTED_ESSAYS_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    essays = data["essays"]
    prompt_text = data["prompt"]
    model_keys = list(MODELS.keys())

    print(f"PERSUADE 2.0 Validation Assessment")
    print(f"Prompt: \"{data['prompt_name']}\"")
    print(f"Essays: {len(essays)} ({len(essays) // 6} per score level)")
    print(f"Models: {len(model_keys)}")
    print(f"Total API calls: {len(essays) * len(model_keys) * 3} (assessment) + "
          f"{len(essays) * len(model_keys)} (contamination)")
    print()

    # =========================================================================
    # PART 1: Assessment
    # =========================================================================
    print("=" * 60)
    print("PART 1: Assessment")
    print("=" * 60)

    results = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "dataset": "PERSUADE 2.0 Corpus",
            "dataset_citation": data["source"],
            "prompt_name": data["prompt_name"],
            "prompt_text": prompt_text,
            "rubric": "PERSUADE/ASAP 6-point holistic scoring",
            "models": {
                key: {
                    "display_name": m["display_name"],
                    "model_id": m["model_id"],
                    "tier": m["tier"],
                }
                for key, m in MODELS.items()
            },
            "total_essays": len(essays),
        },
        "essays": [],
        "summary": {},
    }

    total_cost = 0.0
    total_tokens = 0
    score_matches = {key: 0 for key in model_keys}
    score_within_one = {key: 0 for key in model_keys}

    for essay in essays:
        print(f"\nEssay: {essay['id']} (human score: {essay['human_score']})")

        essay_result = {
            "id": essay["id"],
            "human_score": essay["human_score"],
            "essay_text": essay["essay_text"],
            "word_count": essay["word_count"],
            "assessments": {},
        }

        for model_key in model_keys:
            assessment = run_assessment(essay, prompt_text, model_key)
            essay_result["assessments"][model_key] = assessment

            total_cost += assessment["metadata"]["cost_usd"]
            total_tokens += assessment["metadata"]["total_tokens"]

            model_score = assessment["scoring"].get("score", 0)
            actual = essay["human_score"]
            if model_score == actual:
                score_matches[model_key] += 1
            if abs(model_score - actual) <= 1:
                score_within_one[model_key] += 1

        results["essays"].append(essay_result)

        # Incremental save
        with open(PERSUADE_RESULTS_PATH, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)

    # Compute summary
    num_essays = len(essays)
    results["summary"] = {
        "total_cost_usd": round(total_cost, 4),
        "total_tokens": total_tokens,
        "total_api_calls": num_essays * len(model_keys) * 3,
        "per_model": {
            key: {
                "exact_match_rate": round(score_matches[key] / num_essays, 3),
                "within_one_rate": round(score_within_one[key] / num_essays, 3),
                "exact_matches": score_matches[key],
                "within_one": score_within_one[key],
            }
            for key in model_keys
        },
    }

    with open(PERSUADE_RESULTS_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    # =========================================================================
    # PART 2: Contamination Test
    # =========================================================================
    print()
    print("=" * 60)
    print("PART 2: Contamination Test (score recall without rubric)")
    print("=" * 60)

    contamination = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "dataset": "PERSUADE 2.0",
            "description": (
                "Score recall test: can models guess the human-assigned score "
                "without seeing the rubric?"
            ),
        },
        "results": {},
        "summary": {},
    }

    for model_key in model_keys:
        model_name = MODELS[model_key]["display_name"]
        contamination["results"][model_key] = []

        for essay in essays:
            print(f"  [{model_name}] {essay['id']}...", end=" ", flush=True)
            result = run_contamination_test(essay, prompt_text, model_key)
            contamination["results"][model_key].append(result)
            match_str = "EXACT" if result["exact_match"] else "MISS"
            print(f"guessed={result['guessed_score']} "
                  f"actual={result['actual_score']} ({match_str})")

    # Contamination summary
    for model_key in model_keys:
        model_results = contamination["results"][model_key]
        exact = sum(1 for r in model_results if r["exact_match"])
        within = sum(1 for r in model_results if r["within_one"])
        contamination["summary"][model_key] = {
            "display_name": MODELS[model_key]["display_name"],
            "exact_match_count": exact,
            "within_one_count": within,
            "total_essays": len(model_results),
            "exact_match_rate": round(exact / len(model_results), 3),
            "within_one_rate": round(within / len(model_results), 3),
        }

    with open(PERSUADE_CONTAMINATION_PATH, "w", encoding="utf-8") as f:
        json.dump(contamination, f, indent=2, ensure_ascii=False)

    # =========================================================================
    # FINAL SUMMARY
    # =========================================================================
    print()
    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)

    for model_key in model_keys:
        name = MODELS[model_key]["display_name"]
        assess = results["summary"]["per_model"][model_key]
        contam = contamination["summary"][model_key]

        print(f"\n  {name}:")
        print(f"    Assessment (with rubric):")
        print(f"      Exact match: {assess['exact_matches']}/{num_essays} "
              f"({assess['exact_match_rate']:.0%})")
        print(f"      Within 1:    {assess['within_one']}/{num_essays} "
              f"({assess['within_one_rate']:.0%})")
        print(f"    Contamination (no rubric):")
        print(f"      Exact match: {contam['exact_match_count']}/{num_essays} "
              f"({contam['exact_match_rate']:.0%})")
        print(f"      Within 1:    {contam['within_one_count']}/{num_essays} "
              f"({contam['within_one_rate']:.0%})")

    print(f"\n  Total cost: ${total_cost:.4f}")
    print(f"  Results: {PERSUADE_RESULTS_PATH}")
    print(f"  Contamination: {PERSUADE_CONTAMINATION_PATH}")


if __name__ == "__main__":
    main()
