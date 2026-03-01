# AlignED-Complex-Competencies-Assessment

## What This Project Is
A demonstration that LLMs can reliably assess complex student competencies (analytical thinking, critical thinking, creative thinking). Uses two Gemini models to assess real GRE "Analyse an Argument" essays against the ETS 6-point rubric, with side-by-side comparison to ETS expert scoring.

## Repository Structure
- `eval/` — Python scripts to run Gemini assessments on student essays
  - `config.py` — Model definitions, Google API client, cost tracking
  - `essays.py` — Essay data (prompts, student texts, ETS scores + commentary)
  - `prompts.py` — Three assessment prompt templates (scoring, feedback, next step)
  - `run_assessment.py` — Main runner, outputs data/assessments.json
- `data/` — Generated assessment results (JSON)
- `site/` — Static HTML/CSS/JS site for viewing results
  - Design system copied from AlignED-site (warm parchment palette)

## Tech Stack
- **Eval:** Python 3.11+, google-genai SDK, python-dotenv
- **Site:** Static HTML/CSS/JS, no framework, no build step

## Models
- Gemini 3.1 Pro (frontier) — `gemini-3.1-pro-preview`
- Gemini 3 Flash (lightweight) — `gemini-3-flash-preview`

## Key Design Decisions
- Three separate prompts per essay (prevents score from anchoring feedback)
- JSON output format from models
- Temperature 0 for reproducibility
- ETS ground truth as reference column (score + rater commentary only)

## Security
- API key in `eval/.env` (gitignored)
- Never commit secrets
