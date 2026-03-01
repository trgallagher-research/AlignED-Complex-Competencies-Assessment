"""
Configuration for the Complex Competencies Assessment.

Defines model configs, Google API client, and cost computation.
Adapted from the AlignED ACARA evaluation config pattern.
"""

import os
import time
from pathlib import Path
from dotenv import load_dotenv

# Load .env from this directory
load_dotenv(Path(__file__).parent / ".env", override=True)

# Import Google GenAI SDK
try:
    from google import genai
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False


# =============================================================================
# PATHS
# =============================================================================

# Project directories
PROJECT_DIR = Path(__file__).parent.parent
EVAL_DIR = Path(__file__).parent
DATA_DIR = PROJECT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Output file for assessment results
ASSESSMENTS_PATH = DATA_DIR / "assessments.json"


# =============================================================================
# MODEL DEFINITIONS
# =============================================================================

# Temperature 0 for deterministic, reproducible results
TEMPERATURE = 0

# Max output tokens (generous to avoid truncation with thinking tokens)
MAX_OUTPUT_TOKENS = 4000

# Pricing per token (in USD), updated February 2026
MODELS = {
    "gemini-3.1-pro": {
        "provider": "google",
        "model_id": "gemini-3.1-pro-preview",
        "display_name": "Gemini 3.1 Pro",
        "tier": "frontier",
        "input_price_per_token": 0.00000125,   # $1.25 / 1M tokens
        "output_price_per_token": 0.000005,     # $5.00 / 1M tokens
    },
    "gemini-3-flash": {
        "provider": "google",
        "model_id": "gemini-3-flash-preview",
        "display_name": "Gemini 3 Flash",
        "tier": "lightweight",
        "input_price_per_token": 0.0000001,     # $0.10 / 1M tokens
        "output_price_per_token": 0.0000004,    # $0.40 / 1M tokens
    },
}


# =============================================================================
# GOOGLE API CLIENT
# =============================================================================

# Singleton client instance
_google_client = None


def get_google_client():
    """
    Get or create the Google GenAI client singleton.

    Returns:
        google.genai.Client instance, or None if SDK not available.
    """
    global _google_client

    if not GOOGLE_AVAILABLE:
        return None

    if _google_client is None:
        api_key = os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GOOGLE_API_KEY not set. "
                "Add it to eval/.env or set as environment variable."
            )
        _google_client = genai.Client(api_key=api_key)

    return _google_client


def call_google(model_id: str, prompt: str) -> dict:
    """
    Call a Google model via the google-genai SDK.

    Args:
        model_id: The Google model identifier (e.g. gemini-3-flash-preview).
        prompt: The full prompt text to send.

    Returns:
        Dict with text, token counts, cost, and latency.
    """
    client = get_google_client()
    if client is None:
        raise RuntimeError(
            "Google GenAI SDK not available. Install with: pip install google-genai"
        )

    start = time.time()
    response = client.models.generate_content(
        model=model_id,
        contents=prompt,
        config={
            "temperature": TEMPERATURE,
            "max_output_tokens": MAX_OUTPUT_TOKENS,
        },
    )
    latency_ms = (time.time() - start) * 1000

    # Extract token counts from usage metadata
    prompt_tokens = 0
    completion_tokens = 0
    if hasattr(response, "usage_metadata") and response.usage_metadata:
        prompt_tokens = getattr(
            response.usage_metadata, "prompt_token_count", 0
        ) or 0
        completion_tokens = getattr(
            response.usage_metadata, "candidates_token_count", 0
        ) or 0

    return {
        "text": response.text,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "latency_ms": latency_ms,
    }


def compute_cost(model_key: str, prompt_tokens: int, completion_tokens: int) -> float:
    """
    Compute the cost of an API call in USD.

    Args:
        model_key: Key into the MODELS dict (e.g. 'gemini-3-flash').
        prompt_tokens: Number of input tokens.
        completion_tokens: Number of output tokens.

    Returns:
        Cost in USD as a float.
    """
    model = MODELS[model_key]
    input_cost = prompt_tokens * model["input_price_per_token"]
    output_cost = completion_tokens * model["output_price_per_token"]
    return input_cost + output_cost
