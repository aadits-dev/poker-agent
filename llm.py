"""One shared Gemini client for the agent and the baseline, so both get the same model, settings,
retry policy and pacing, and so every call reports tokens and timing.

Settings are module constants and are saved with every eval run (see run_eval.py).
"""
import os
import time

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")
TEMPERATURE = 0
MAX_ATTEMPTS = 5          # per model call; waits 3, 6, 12, 24 seconds between attempts
REQUEST_TIMEOUT_MS = 60000
MIN_CALL_INTERVAL_S = float(os.environ.get("MIN_CALL_INTERVAL", "4.2"))  # keeps under ~14 requests/minute

_client = None
_last_call_at = 0.0


def _api_key():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key or not key.isascii() or any(ch.isspace() for ch in key):
        raise RuntimeError("GEMINI_API_KEY is missing or contains a non-ASCII or whitespace character (usually a bad paste). "
                           "Set it again with: export GEMINI_API_KEY=PASTE_KEY_HERE (one line, no quotes).")
    return key


def _get_client():
    global _client
    if _client is None:  # keep one client alive for the whole run
        from google import genai
        from google.genai import types
        _client = genai.Client(api_key=_api_key(),
                               http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS))
    return _client


def usage_of(resp):
    """Input and output token counts. Thinking tokens are billed as output, so they are added to it."""
    um = getattr(resp, "usage_metadata", None)
    inp = (getattr(um, "prompt_token_count", 0) or 0) if um else 0
    out = ((getattr(um, "candidates_token_count", 0) or 0) + (getattr(um, "thoughts_token_count", 0) or 0)) if um else 0
    return {"input_tokens": inp, "output_tokens": out}


def generate(contents, system, tools=None, model=None, thinking_level=None):
    """Call Gemini with retries. Returns (response, meta).
    meta: latency_s (API time incl. retry waits, excl. pacing), pacing_wait_s, retry_wait_s, attempts."""
    global _last_call_at
    from google import genai
    from google.genai import types

    pacing = max(0.0, MIN_CALL_INTERVAL_S - (time.time() - _last_call_at))
    if pacing:
        time.sleep(pacing)
    cfg_args = dict(system_instruction=system, temperature=TEMPERATURE)
    if tools:
        cfg_args["tools"] = tools
        cfg_args["automatic_function_calling"] = types.AutomaticFunctionCallingConfig(disable=True)  # we run the loop
    if thinking_level:  # F7: limit how long the model thinks (thinking tokens are most of the output tokens and the latency)
        cfg_args["thinking_config"] = types.ThinkingConfig(thinking_level=thinking_level)
    cfg = types.GenerateContentConfig(**cfg_args)

    t0 = time.time()
    retry_wait = 0.0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            resp = _get_client().models.generate_content(model=model or MODEL, contents=contents, config=cfg)
            break
        except Exception as e:  # overloaded, dropped connection, rate limit: wait and retry
            retryable = (not isinstance(e, (genai.errors.ClientError, RuntimeError, UnicodeError))
                         or getattr(e, "code", None) == 429)
            if not retryable or attempt == MAX_ATTEMPTS:
                _last_call_at = time.time()
                raise
            wait = 2 ** (attempt - 1) * 3
            time.sleep(wait)
            retry_wait += wait
    _last_call_at = time.time()
    return resp, {"latency_s": round(time.time() - t0, 3), "pacing_wait_s": round(pacing, 3),
                  "retry_wait_s": round(retry_wait, 3), "attempts": attempt}
