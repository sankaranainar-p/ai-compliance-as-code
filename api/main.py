"""
api/main.py — FastAPI application for the AI Compliance-as-Code VS Code plugin.

Single endpoint:
    POST /analyze
        • Runs static_scanner.scan() on the submitted code.
        • Builds the system + user prompts.
        • Dispatches to the configured LLM provider (Ollama or Anthropic).
        • Parses the JSON array response into ComplianceFinding objects.
        • Falls back to static-analysis-only findings when the LLM is unavailable.

Environment variables:
    LLM_PROVIDER        "ollama" (default) or "anthropic"
    OLLAMA_BASE_URL     Base URL for the Ollama server (default: http://localhost:11434)
    OLLAMA_MODEL        Model tag to use with Ollama (default: llama3.2)
    ANTHROPIC_API_KEY   Required when LLM_PROVIDER=anthropic.
    RULE_PACK_DIR       Optional. Directory that contains the JSON rule packs.
                        Defaults to "<project_root>/rules/".
"""

from __future__ import annotations

import difflib
import json
import logging
import os
import re
import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

import anthropic
import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

# ---------------------------------------------------------------------------
# Path bootstrap — allow running the API from the project root directly
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent          # api/
_ROOT = _HERE.parent                              # project root
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from api.fallback import build_fallback_findings  # noqa: E402
from api.schemas import AnalyzeRequest, AnalyzeResponse, ComplianceFinding  # noqa: E402
from arbitration import ArbitrationStrategy, FixedConfidenceMerge  # noqa: E402
from detectors import Detector, LLMDetector, StaticScannerDetector  # noqa: E402
from prompts.system_prompt import build_system_prompt  # noqa: E402
from prompts.user_turn import build_user_turn  # noqa: E402
from scanner.static_scanner import scan  # noqa: E402

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
_DEFAULT_RULE_PACK_DIR = _ROOT / "rules"

# Map regulation name keywords to rule pack filenames.
# Keys are lowercase; _resolve_rule_pack() normalises input before lookup.
_REGULATION_TO_PACK: dict[str, str] = {
    "gdpr":    "gdpr.json",
    "pci":     "pci_dss.json",
    "pci dss": "pci_dss.json",
    "mica":    "mica.json",
}

# Errors that mean the Anthropic API itself is unavailable / unrecoverable
_LLM_UNAVAILABLE_EXCEPTIONS = (
    anthropic.AuthenticationError,
    anthropic.PermissionDeniedError,
)

# ---------------------------------------------------------------------------
# LLM provider config (read once at import time; tests may patch os.getenv)
# ---------------------------------------------------------------------------
def _llm_provider() -> str:
    return os.getenv("LLM_PROVIDER", "ollama").lower().strip()

def _ollama_base_url() -> str:
    return os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")

def _ollama_model() -> str:
    return os.getenv("OLLAMA_MODEL", "llama3.2")

# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
app = FastAPI(
    title="AI Compliance-as-Code",
    description="Analyses source code for GDPR / PCI DSS compliance violations using Claude.",
    version="1.0.0",
)


# ---------------------------------------------------------------------------
# Helper: resolve rule pack path
# ---------------------------------------------------------------------------

def _resolve_rule_pack(regulation: str) -> Path:
    """Return the Path to the rule pack JSON for *regulation*.

    Raises HTTPException(400) if no matching pack is found.
    """
    rule_pack_dir = Path(os.getenv("RULE_PACK_DIR", str(_DEFAULT_RULE_PACK_DIR)))
    key = regulation.lower().strip()

    for keyword, filename in _REGULATION_TO_PACK.items():
        if keyword in key:
            pack_path = rule_pack_dir / filename
            if pack_path.exists():
                return pack_path
            raise HTTPException(
                status_code=500,
                detail=f"Rule pack file not found: {pack_path}",
            )

    raise HTTPException(
        status_code=400,
        detail=(
            f"Unknown regulation '{regulation}'. "
            f"Supported values: gdpr, mica, pci, pci dss"
        ),
    )


# ---------------------------------------------------------------------------
# Helper: cached system-prompt construction
# ---------------------------------------------------------------------------


@lru_cache(maxsize=32)
def _build_system_prompt_cached(
    regulation: str,
    rule_pack_path: str,
    _mtime_ns: int,
) -> str:
    """Cached wrapper around build_system_prompt().

    The rule packs are static JSON files, but the previous implementation
    re-read and re-rendered them on every /analyze request.  ``_mtime_ns`` is
    part of the cache key rather than being unused: editing a rule pack changes
    the mtime and therefore transparently invalidates the entry, so operators
    can still tune rules without restarting the service.
    """
    return build_system_prompt(regulation, Path(rule_pack_path))


def _system_prompt_for(regulation: str, rule_pack_path: Path) -> str:
    """Return the (cached) system prompt for *regulation*."""
    try:
        mtime_ns = rule_pack_path.stat().st_mtime_ns
    except OSError:
        # Cannot stat — fall back to an uncached build so the real error
        # surfaces from build_system_prompt() itself.
        return build_system_prompt(regulation, rule_pack_path)
    return _build_system_prompt_cached(regulation, str(rule_pack_path), mtime_ns)


# ---------------------------------------------------------------------------
# Helper: strip markdown fences from raw LLM text
# ---------------------------------------------------------------------------

def _strip_fences(text: str) -> str:
    """Remove markdown code fences that wrap an LLM response.

    Only fence markers at the start of a line are removed.  Backticks that
    appear inside the payload are preserved, because they are frequently part
    of a finding's ``snippet`` field and stripping them corrupts the source
    code we report back to the developer.
    """
    text = text.strip()
    if not text.startswith("```"):
        return text

    lines = text.splitlines()
    # Drop the opening fence line (```/```json/```JSON etc.)
    lines = lines[1:]
    # Drop the matching closing fence if present.
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip().startswith("```"):
            del lines[i]
            break
    return "\n".join(lines).strip()


def _iter_json_candidates(text: str):
    """Yield every syntactically valid JSON array/object embedded in *text*.

    Uses ``json.JSONDecoder.raw_decode`` at each ``[``/``{`` position, so a
    candidate is only produced when it actually parses.  This avoids the
    greedy-regex failure modes where prose brackets ("[see rule 5]") or a
    leading object followed by an array produce unparseable slices.

    Yields:
        Tuples of (start_index, parsed_value).
    """
    decoder = json.JSONDecoder()
    for match in re.finditer(r'[\[{]', text):
        start = match.start()
        try:
            value, _ = decoder.raw_decode(text, start)
        except ValueError:
            continue
        yield start, value


def _extract_json_array(text: str) -> str:
    """Extract the first JSON array or object block from *text*."""
    # First, attempt to repair any trailing truncation in a top-level array
    trimmed = text.strip()
    if trimmed.startswith("[") and not trimmed.endswith("]"):
        last_brace = trimmed.rfind("}")
        if last_brace != -1:
            candidate = trimmed[:last_brace + 1] + "]"
            try:
                parsed = json.loads(candidate)
                if isinstance(parsed, list):
                    return candidate
            except json.JSONDecodeError:
                pass

    first_object: Optional[dict] = None

    for _, value in _iter_json_candidates(text):
        # A list of findings is exactly what we want.
        if isinstance(value, list):
            if value and isinstance(value[0], dict):
                return json.dumps(value)
            elif not value:
                return json.dumps([])
        # Remember the first object, but keep scanning for a real array —
        # a wrapper object may appear before the findings array in prose.
        if isinstance(value, dict) and first_object is None:
            first_object = value

    if first_object is not None:
        for key in ("violations", "findings", "results", "issues"):
            nested = first_object.get(key)
            if isinstance(nested, list):
                return json.dumps(nested)
        # Single finding object — wrap it in an array.
        return json.dumps([first_object])

    return text


# ---------------------------------------------------------------------------
# Provider: Ollama
# ---------------------------------------------------------------------------

class OllamaTimeoutError(RuntimeError):
    """Raised when the Ollama HTTP request exceeds the configured timeout."""


@lru_cache(maxsize=32)
def _condense_system_prompt(system_prompt: str) -> str:
    """Strip the system prompt down to rule IDs + titles only for Ollama."""
    rule_lines = re.findall(
        r'^\s+\[(\S+)\]\s+(.+?)\s+\(default severity: (\w+)\)',
        system_prompt,
        re.MULTILINE,
    )

    # Build a compact rules block
    compact_rules = "\n".join(
        f"  [{rid}]  {title}  (severity: {sev})"
        for rid, title, sev in rule_lines
    )

    # Locate the CONFIDENCE CALIBRATION GUIDANCE or OUTPUT FORMAT block
    calib_marker = "CONFIDENCE CALIBRATION GUIDANCE"
    calib_start = system_prompt.find(calib_marker)
    if calib_start != -1:
        output_format_block = system_prompt[calib_start:].strip()
    else:
        output_fmt_marker = "OUTPUT FORMAT"
        output_fmt_start = system_prompt.find(output_fmt_marker)
        output_format_block = (
            system_prompt[output_fmt_start:].strip()
            if output_fmt_start != -1
            else ""
        )

    # Locate the regulation metadata block
    reg_marker = "ACTIVE REGULATION:"
    reg_start = system_prompt.find(reg_marker)
    role_marker = "ACTIVE RULE PACK"
    role_end = system_prompt.find(role_marker)
    regulation_block = (
        system_prompt[reg_start:role_end].strip()
        if reg_start != -1 and role_end != -1
        else ""
    )

    condensed = (
        "You are a compliance code analyser. "
        "Find violations and return ONLY a JSON array — no prose, no fences.\n\n"
        f"{regulation_block}\n\n"
        f"RULES (ID + title only — cite these IDs in your findings):\n{compact_rules}\n\n"
        f"{output_format_block}"
    )
    return condensed


# Instruction prepended to every Ollama prompt to suppress prose wrapping.
_OLLAMA_JSON_PREAMBLE = (
    "IMPORTANT: You must respond with ONLY a valid JSON array. "
    "No explanation, no markdown, no code fences, no text before or after the JSON. "
    "Start your response with [ and end with ]. "
    "Each element in the array must be a JSON object matching the schema in your instructions.\n\n"
)


def _call_ollama(system_prompt: str, user_turn: str) -> str:
    """POST to the Ollama /api/generate endpoint and return cleaned JSON text."""
    base_url = _ollama_base_url()
    model = _ollama_model()
    condensed_system = _condense_system_prompt(system_prompt)
    full_prompt = _OLLAMA_JSON_PREAMBLE + condensed_system + "\n\n" + user_turn

    logger.debug(
        "Ollama request: model=%s prompt_chars=%d\n%s",
        model,
        len(full_prompt),
        full_prompt[:800],
    )

    num_predict = int(os.getenv("OLLAMA_NUM_PREDICT", "1024"))
    temperature = float(os.getenv("OLLAMA_TEMPERATURE", "0.0"))
    think_enabled = os.getenv("OLLAMA_THINK", "false").lower() == "true"

    payload: dict[str, Any] = {
        "model": model,
        "prompt": full_prompt,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_predict": num_predict,
        },
    }
    if not think_enabled and "qwen3" in model.lower():
        payload["think"] = False

    try:
        resp = httpx.post(
            f"{base_url}/api/generate",
            json=payload,
            timeout=180.0,
        )
        resp.raise_for_status()
    except httpx.TimeoutException as exc:
        raise OllamaTimeoutError(f"Ollama request timed out after 180s: {exc}") from exc
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"Ollama HTTP {exc.response.status_code}: {exc.response.text[:200]}"
        ) from exc
    except httpx.RequestError as exc:
        raise RuntimeError(f"Ollama connection error: {exc}") from exc

    try:
        data = resp.json()
    except Exception as exc:
        raise RuntimeError(f"Ollama returned non-JSON body: {resp.text[:200]}") from exc

    raw = data.get("response")
    if raw is None:
        raise RuntimeError(f"Ollama response missing 'response' field: {list(data.keys())}")

    # Log the raw response before cleaning so the exact model output is visible.
    logger.debug("Ollama raw response (chars=%d):\n%s", len(raw), raw[:500])

    cleaned = _strip_fences(raw)
    cleaned = _extract_json_array(cleaned)

    logger.debug("Ollama cleaned response: %r", cleaned[:300])

    # Validate we can parse it before handing back to _parse_findings
    try:
        json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.warning("Ollama response not parseable as JSON: %r", cleaned[:500])
        raise RuntimeError(
            f"Ollama response could not be parsed as JSON after cleaning: {exc}"
        ) from exc

    return cleaned


# ---------------------------------------------------------------------------
# Provider: Anthropic
# ---------------------------------------------------------------------------

def _anthropic_model() -> str:
    return os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")

def _gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

def _deepinfra_model() -> str:
    return os.getenv("DEEPINFRA_MODEL", "deepseek-ai/DeepSeek-V3")

def _call_anthropic(system_prompt: str, user_turn: str) -> str:
    """Send a request to Anthropic Messages API and return cleaned JSON text.

    Raises:
        anthropic.AuthenticationError / PermissionDeniedError — propagated as-is.
        RuntimeError — when the API returns a non-text or empty response, or
                       when the message contains "credit" (quota exhausted).
    """
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY environment variable is not set.")

    model = _anthropic_model()
    temperature = float(os.getenv("ANTHROPIC_TEMPERATURE", "0.0"))
    client = anthropic.Anthropic(api_key=api_key)

    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": 4096,
        "temperature": temperature,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_turn}],
    }

    try:
        with client.messages.stream(**kwargs) as stream:
            message = stream.get_final_message()
    except _LLM_UNAVAILABLE_EXCEPTIONS:
        raise
    except Exception as exc:
        if "credit" in str(exc).lower():
            raise RuntimeError(str(exc)) from exc
        raise

    for block in message.content:
        if block.type == "text":
            cleaned = _extract_json_array(_strip_fences(block.text))
            return cleaned

    raise RuntimeError("Anthropic returned no text content block.")


# ---------------------------------------------------------------------------
# Provider: Google Gemini (REST API via httpx)
# ---------------------------------------------------------------------------

def _call_gemini(system_prompt: str, user_turn: str) -> str:
    """POST to the Gemini generateContent REST endpoint and return cleaned JSON text."""
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable is not set.")

    model = _gemini_model()
    temperature = float(os.getenv("GEMINI_TEMPERATURE", "0.0"))
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    payload: dict[str, Any] = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_turn}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": 4096,
            "responseMimeType": "application/json",
        },
    }

    try:
        resp = httpx.post(url, params={"key": api_key}, json=payload, timeout=180.0)
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"Gemini HTTP {exc.response.status_code}: {exc.response.text[:250]}") from exc
    except httpx.RequestError as exc:
        raise RuntimeError(f"Gemini connection error: {exc}") from exc

    data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini returned no candidates: {str(data)[:250]}")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    if not text.strip():
        raise RuntimeError("Gemini returned empty text content.")

    cleaned = _extract_json_array(_strip_fences(text))
    json.loads(cleaned)
    return cleaned


# ---------------------------------------------------------------------------
# Provider: DeepInfra (OpenAI-compatible REST API via httpx)
# ---------------------------------------------------------------------------

def _strip_think_blocks(text: str) -> str:
    """Remove <think>...</think> reasoning tags emitted by reasoning models (e.g., DeepSeek-R1)."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()


def _call_deepinfra(system_prompt: str, user_turn: str) -> str:
    """POST to DeepInfra's OpenAI-compatible chat completions endpoint and return cleaned JSON text."""
    api_key = os.getenv("DEEPINFRA_API_KEY")
    if not api_key:
        raise RuntimeError("DEEPINFRA_API_KEY environment variable is not set.")

    model = _deepinfra_model()
    temperature = float(os.getenv("DEEPINFRA_TEMPERATURE", "0.0"))
    base_url = os.getenv("DEEPINFRA_BASE_URL", "https://api.deepinfra.com/v1/openai").rstrip("/")

    payload: dict[str, Any] = {
        "model": model,
        "temperature": temperature,
        "max_tokens": 4096,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_turn},
        ],
    }

    try:
        resp = httpx.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=180.0,
        )
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"DeepInfra HTTP {exc.response.status_code}: {exc.response.text[:250]}") from exc
    except httpx.RequestError as exc:
        raise RuntimeError(f"DeepInfra connection error: {exc}") from exc

    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"DeepInfra returned no choices: {str(data)[:250]}")
    raw = (choices[0].get("message") or {}).get("content") or ""
    if not raw.strip():
        raise RuntimeError("DeepInfra returned empty content.")

    cleaned = _extract_json_array(_strip_fences(_strip_think_blocks(raw)))
    json.loads(cleaned)
    return cleaned


# ---------------------------------------------------------------------------
# Dispatcher: call_llm
# ---------------------------------------------------------------------------

def call_llm(system_prompt: str, user_turn: str) -> Tuple[str, str]:
    """Route to the configured LLM provider and return (raw_text, provider_name).

    Provider is selected via the LLM_PROVIDER environment variable:
        "ollama"     → _call_ollama()    (default)
        "anthropic"  → _call_anthropic()
        "gemini"     → _call_gemini()
        "deepinfra"  → _call_deepinfra()
    """
    provider = _llm_provider()
    if provider == "anthropic":
        return _call_anthropic(system_prompt, user_turn), "anthropic"
    if provider == "gemini":
        return _call_gemini(system_prompt, user_turn), "gemini"
    if provider == "deepinfra":
        return _call_deepinfra(system_prompt, user_turn), "deepinfra"
    # Default to Ollama for any other value (including "ollama")
    return _call_ollama(system_prompt, user_turn), "ollama"


# ---------------------------------------------------------------------------
# Helper: parse LLM JSON output
# ---------------------------------------------------------------------------

def _parse_findings(
    raw_text: str,
    file_path: str,
) -> List[ComplianceFinding]:
    """Parse the JSON array returned by the LLM into ComplianceFinding objects.

    Applies fence stripping and array extraction as a final safety net before
    parsing, even though _call_ollama already does this — _call_anthropic
    feeds text through here too.
    """
    text = _strip_fences(raw_text)
    text = _extract_json_array(text)

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM response is not valid JSON: {exc}\n\nRaw:\n{raw_text[:500]}") from exc

    if not isinstance(data, list):
        raise ValueError(f"Expected JSON array from LLM, got {type(data).__name__}")

    _sev_order = {"high": 0, "medium": 1, "low": 2}
    findings: List[ComplianceFinding] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        # Inject file_path if the model omitted it
        item.setdefault("file", file_path)
        raw_conf = item.get("confidence")
        if raw_conf is None:
            item["confidence"] = None
            item["parse_failure"] = True
        else:
            try:
                c_val = float(raw_conf)
                if 0.0 < c_val <= 1.0:
                    item["confidence"] = c_val
                    item["parse_failure"] = False
                else:
                    item["confidence"] = None
                    item["parse_failure"] = True
            except (ValueError, TypeError):
                item["confidence"] = None
                item["parse_failure"] = True

        try:
            findings.append(ComplianceFinding(**item))
        except (ValidationError, TypeError):
            # Skip malformed findings rather than failing the whole response
            continue

    # Sort defensively — the LLM is instructed to order findings but may not
    findings.sort(key=lambda f: _sev_order.get(f.severity, 99))
    return findings


# ---------------------------------------------------------------------------
# Helper: deduplicate merged findings
# ---------------------------------------------------------------------------

_TITLE_SIMILARITY_THRESHOLD = 0.80

_default_static_detector = StaticScannerDetector()
_default_llm_detector = LLMDetector()
_default_arbitration_strategy = FixedConfidenceMerge()


def _deduplicate_findings(findings: List[ComplianceFinding]) -> List[ComplianceFinding]:
    """Remove near-duplicate findings from a merged LLM + static-scanner list.

    Delegates to FixedConfidenceMerge.deduplicate() to preserve backward compatibility.
    """
    return _default_arbitration_strategy.deduplicate(findings)


# ---------------------------------------------------------------------------
# POST /analyze
# ---------------------------------------------------------------------------

def run_analysis(
    request: AnalyzeRequest,
    static_detector: Optional[Detector] = None,
    llm_detector: Optional[LLMDetector] = None,
    arbitration_strategy: Optional[ArbitrationStrategy] = None,
) -> AnalyzeResponse:
    """Core analysis pipeline with pluggable detectors and arbitration strategy."""
    t0 = time.perf_counter()

    if static_detector is None:
        static_detector = _default_static_detector
    if llm_detector is None:
        llm_detector = _default_llm_detector
    if arbitration_strategy is None:
        arbitration_strategy = _default_arbitration_strategy

    # Step 1 — static pre-scan (always runs)
    hint_dict = scan(request.code, file_path=request.file_path)

    # Step 2 — resolve rule pack (validates regulation; raises HTTPException 400 if unknown)
    _resolve_rule_pack(request.regulation)

    # Step 3 — static scanner findings (always generated; used for merge + fallback)
    if hasattr(static_detector, "detect_with_hint"):
        static_findings = static_detector.detect_with_hint(
            request.code, hint_dict, file_path=request.file_path
        )
    else:
        static_findings = static_detector.detect(
            request.code, file_path=request.file_path, regulation=request.regulation
        )

    # Step 4 — call LLM and parse response
    llm_unavailable = False
    llm_provider = "none"
    llm_findings: List[ComplianceFinding] = []

    try:
        if hasattr(llm_detector, "detect_with_provider_info"):
            llm_findings, llm_provider = llm_detector.detect_with_provider_info(
                request.code,
                hint=hint_dict,
                file_path=request.file_path,
                regulation=request.regulation,
                extra_context=request.extra_context,
            )
        else:
            llm_findings = llm_detector.detect(
                request.code,
                file_path=request.file_path,
                regulation=request.regulation,
                extra_context=request.extra_context,
            )
            llm_provider = _llm_provider()
    except OllamaTimeoutError as exc:
        llm_unavailable = True
        llm_provider = "ollama-timeout"
        logger.warning("LLM timed out; falling back to static findings: %s", exc)
    except _LLM_UNAVAILABLE_EXCEPTIONS as exc:
        llm_unavailable = True
        logger.warning(
            "LLM rejected our credentials; falling back to static findings: %s", exc
        )
    except ValueError as exc:
        llm_unavailable = True
        logger.warning(
            "LLM returned an unparseable response; falling back to static findings: %s",
            exc,
        )
    except Exception:
        llm_unavailable = True
        # Still degrade gracefully — a broken LLM must never fail the request —
        # but record the traceback so genuine bugs are not hidden.
        logger.exception("Unexpected LLM error; falling back to static findings")

    # Step 5 — arbitration and deduplication via ArbitrationStrategy
    # Preserve specific failure labels (e.g. "ollama-timeout"); reset everything
    # else to "none" so the response always reflects the true outcome.
    if llm_unavailable and llm_provider not in ("ollama-timeout",):
        llm_provider = "none"

    findings = arbitration_strategy.arbitrate(
        static_findings=static_findings,
        llm_findings=[] if llm_unavailable else llm_findings,
    )

    duration_ms = (time.perf_counter() - t0) * 1000.0

    return AnalyzeResponse(
        findings=findings,
        llm_unavailable=llm_unavailable,
        scanner_hint=hint_dict,
        duration_ms=round(duration_ms, 2),
        regulation=request.regulation,
        file_path=request.file_path,
        llm_provider=llm_provider,
    )


@app.post("/analyze", response_model=AnalyzeResponse)
def analyze(request: AnalyzeRequest) -> AnalyzeResponse:
    """Analyse source code for compliance violations.

    1. Run the static pre-scanner.
    2. Resolve the regulation's rule pack.
    3. Run static detector.
    4. Call LLM detector and parse response.
    5. Arbitrate findings using the configured ArbitrationStrategy (default: FixedConfidenceMerge).
    """
    return run_analysis(request)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Dev server entry-point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="0.0.0.0", port=8001, reload=True)
