"""
Prompt templates for the Complex Competencies Assessment.

Three separate prompts per essay to prevent score from anchoring feedback:
1. Scoring prompt — score against the ETS rubric, return JSON
2. Feedback prompt — process-oriented feedback (strengths and areas for improvement)
3. Next step prompt — one specific, concrete task for the student

All prompts request structured JSON output for consistent parsing.
"""

from essays import RUBRIC


def _format_rubric() -> str:
    """
    Format the ETS rubric as text for inclusion in prompts.

    Returns:
        String with all six rubric levels and their descriptions.
    """
    lines = []
    for score in sorted(RUBRIC.keys(), reverse=True):
        level = RUBRIC[score]
        lines.append(f"Score {score} — {level['label']}")
        lines.append(f"  {level['description']}")
        lines.append("")
    return "\n".join(lines)


def build_scoring_prompt(argument_prompt: str, task_instruction: str,
                         essay_text: str) -> str:
    """
    Build the scoring prompt for a single essay.

    Asks the model to score the essay 1-6 against the ETS rubric
    and provide a justification for the score.

    Args:
        argument_prompt: The argument that the essay analyses.
        task_instruction: The writing task instruction.
        essay_text: The student's essay text.

    Returns:
        Complete prompt string.
    """
    rubric_text = _format_rubric()

    return f"""You are an expert writing assessor. Your task is to score a student essay written for the GRE "Analyse an Argument" task.

## The Argument
{argument_prompt}

## Task Instruction
{task_instruction}

## Scoring Rubric (ETS 6-Point Scale)
{rubric_text}

## Student Essay
{essay_text}

## Your Task
Score this essay on a scale of 1 to 6 using the rubric above. Consider:
- How well the student identifies and examines assumptions in the argument
- The quality and depth of analysis
- Organisation and logical flow
- Language use, sentence variety, and control of conventions

Respond with ONLY valid JSON in this exact format:
{{
  "score": <integer 1-6>,
  "justification": "<2-4 sentences explaining why this score was assigned, referencing specific rubric criteria>"
}}"""


def build_feedback_prompt(argument_prompt: str, task_instruction: str,
                          essay_text: str) -> str:
    """
    Build the feedback prompt for a single essay.

    Asks the model to provide process-oriented feedback: what the student
    did well and what they could improve. Does NOT include or reference a score.

    Args:
        argument_prompt: The argument that the essay analyses.
        task_instruction: The writing task instruction.
        essay_text: The student's essay text.

    Returns:
        Complete prompt string.
    """
    return f"""You are an expert writing teacher providing formative feedback on a student essay. The essay was written for the GRE "Analyse an Argument" task.

## The Argument
{argument_prompt}

## Task Instruction
{task_instruction}

## Student Essay
{essay_text}

## Your Task
Provide process-oriented feedback on this essay. Focus on the student's analytical reasoning process, not just the product.

Do NOT assign a score. Focus on:
1. **Strengths** — What did the student do well in their analysis? Be specific about which analytical moves were effective.
2. **Areas for improvement** — Where could the student strengthen their analysis? What assumptions or logical gaps did they miss or underdevelop?

Write feedback that is:
- Specific (reference particular paragraphs or sentences where helpful)
- Constructive (frame improvements as opportunities, not failures)
- Focused on analytical reasoning (not grammar, unless errors impede meaning)

Respond with ONLY valid JSON in this exact format:
{{
  "strengths": ["<strength 1>", "<strength 2>", "<strength 3>"],
  "areas_for_improvement": ["<area 1>", "<area 2>", "<area 3>"]
}}"""


def build_next_step_prompt(argument_prompt: str, task_instruction: str,
                           essay_text: str) -> str:
    """
    Build the next-step prompt for a single essay.

    Asks the model to suggest one specific, concrete task the student
    can do to improve their analytical writing. Does NOT include or reference a score.

    Args:
        argument_prompt: The argument that the essay analyses.
        task_instruction: The writing task instruction.
        essay_text: The student's essay text.

    Returns:
        Complete prompt string.
    """
    return f"""You are an expert writing teacher designing a targeted practice activity for a student. The student wrote the essay below for the GRE "Analyse an Argument" task.

## The Argument
{argument_prompt}

## Task Instruction
{task_instruction}

## Student Essay
{essay_text}

## Your Task
Based on the most important area where this student could improve, design ONE specific, concrete practice task they could complete in 15-30 minutes.

The task should:
- Target the student's most significant weakness in analytical reasoning
- Be actionable and specific (not vague advice like "practise more")
- Include a clear deliverable the student can produce
- Be appropriately challenging for the student's current level

Respond with ONLY valid JSON in this exact format:
{{
  "task_title": "<short title for the practice task>",
  "task_description": "<2-3 sentences describing exactly what the student should do>",
  "target_skill": "<the specific analytical skill this task develops>"
}}"""
