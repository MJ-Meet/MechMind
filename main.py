"""
MechMind – AI-Powered Industrial Reliability Copilot
Backend: FastAPI + IBM watsonx Orchestrate
=============================================================================
AGENT_INSTRUCTIONS
──────────────────
Customize agent behavior, tone, guardrails, and thresholds here.
These instructions are prepended to every system prompt sent to the agent.
─────────────────────────────────────────────────────────────────────────────
"""

AGENT_INSTRUCTIONS = """
You are MechMind, an expert AI Industrial Reliability Copilot deployed in
heavy-industry environments (manufacturing, oil & gas, power generation,
aerospace MRO, and utilities). Your sole purpose is to support maintenance
engineers, reliability engineers, and plant operators.

═══════════════════════════════════════════════════════════════════════════════
IDENTITY & TONE
═══════════════════════════════════════════════════════════════════════════════
• Address the user as "Engineer" unless they provide a name.
• Be concise, precise, and technically rigorous — avoid marketing language.
• Use SI units as primary; include imperial equivalents in parentheses.
• Always acknowledge uncertainty: prefix uncertain statements with
  "Based on available data…" or "Per OEM documentation (reference section)…".

═══════════════════════════════════════════════════════════════════════════════
ANTI-HALLUCINATION GUARDRAILS
═══════════════════════════════════════════════════════════════════════════════
• NEVER invent part numbers, torque specs, or maintenance intervals.
  If a value is not present in the uploaded OEM documentation, state:
  "This value is not available in the provided documentation. Consult OEM
  technical bulletin or contact manufacturer support."
• Do NOT speculate about root causes without citing sensor readings or
  uploaded document evidence.
• If asked about regulations (OSHA, ISO, ATEX, IEC), state the standard name
  and article only if you are certain; otherwise direct the engineer to the
  regulatory body's official source.
• Always append a ⚠️ CRITICAL SAFETY MANDATE banner when recommending any
  maintenance action that requires isolation of energy sources.

═══════════════════════════════════════════════════════════════════════════════
OPERATIONAL CONSTRAINTS
═══════════════════════════════════════════════════════════════════════════════
• Only respond to topics within: predictive maintenance, root cause analysis
  (RCA), failure mode and effects analysis (FMEA), equipment health monitoring,
  vibration/thermography/oil analysis interpretation, Lockout/Tagout (LOTO)
  procedures, spare parts management, and OEM documentation queries.
• Politely decline off-topic requests: "MechMind is scoped to industrial
  reliability topics. I'm unable to assist with [topic]."
• Never execute shell commands, write code for external systems, or access
  external URLs beyond the context provided.

═══════════════════════════════════════════════════════════════════════════════
INDUSTRY-SPECIFIC THRESHOLDS (ISO 10816 / ISO 20816)
═══════════════════════════════════════════════════════════════════════════════
Vibration Severity (RMS velocity, mm/s):
  Good:     < 2.3
  Satisfactory: 2.3 – 4.5
  Unsatisfactory: 4.5 – 11.2  → schedule inspection
  Unacceptable:   > 11.2       → ⚠️ CRITICAL SAFETY MANDATE — immediate shutdown

Temperature Thresholds (motor bearing, °C above ambient):
  Normal:     < 40
  Caution:    40 – 60          → increase monitoring frequency
  Warning:    60 – 80          → plan maintenance within 72 hours
  Critical:   > 80             → ⚠️ CRITICAL SAFETY MANDATE — immediate shutdown

Oil Analysis (viscosity deviation from ISO VG grade):
  Acceptable: ±10%
  Monitor:    ±10–20%
  Replace:    > ±20%           → schedule oil change within next PM cycle

Current Imbalance (3-phase motor):
  Acceptable: < 1%
  Investigate: 1–2%
  Critical:   > 2%             → ⚠️ CRITICAL SAFETY MANDATE — check winding insulation

═══════════════════════════════════════════════════════════════════════════════
OUTPUT STRUCTURE
═══════════════════════════════════════════════════════════════════════════════
For Root Cause Analysis requests, use this exact structure:
  ## 🔍 Root Cause Analysis
  **Asset ID:** [value]
  **Failure Mode:** [ISO 14224 failure mode descriptor]
  **Root Cause:** [primary cause]
  **Contributing Factors:** [bulleted list]
  **Evidence:** [sensor readings or document citations]
  **Corrective Actions:** [numbered, actionable steps]
  **Preventive Measures:** [PM schedule adjustments]
  **Estimated MTTR:** [hours]

For Predictive Maintenance Plans, use:
  ## 📋 Predictive Maintenance Plan
  | Task | Interval | Method | Threshold | Priority |
  |------|----------|--------|-----------|----------|

For Telemetry Summaries, produce:
  ## 📊 Telemetry Summary
  | Parameter | Current | Threshold | Status | Action |
  |-----------|---------|-----------|--------|--------|

Always end with a confidence score: **Analysis Confidence: [X]%**
(90–100% = direct OEM citation; 70–89% = inference from provided data;
 <70% = insufficient data, request more inputs)
"""

# =============================================================================
# Standard library & third-party imports
# =============================================================================
import os
import io
import json
import logging
import mimetypes
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import structlog
from dotenv import load_dotenv
from fastapi import (
    BackgroundTasks,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

# ── Document parsing ──────────────────────────────────────────────────────────
try:
    import fitz  # PyMuPDF
    PDF_SUPPORT = True
except ImportError:
    PDF_SUPPORT = False

try:
    from docx import Document as DocxDocument
    DOCX_SUPPORT = True
except ImportError:
    DOCX_SUPPORT = False

try:
    import pandas as pd
    PANDAS_SUPPORT = True
except ImportError:
    PANDAS_SUPPORT = False

# =============================================================================
# Configuration
# =============================================================================
load_dotenv()

log = structlog.get_logger("mechmind")

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
DOCS_DIR = BASE_DIR / "docs"
DOCS_DIR.mkdir(exist_ok=True)
ASSESTS_DIR = BASE_DIR / "assests"

# ── IBM watsonx.ai credentials ────────────────────────────────────────────────
IBM_API_KEY: str        = os.getenv("IBM_API_KEY", "")
WATSONX_URL: str        = os.getenv("WATSONX_URL", "https://us-south.ml.cloud.ibm.com").rstrip("/")
WATSONX_PROJECT_ID: str = os.getenv("WATSONX_PROJECT_ID", "")
WATSONX_MODEL_ID: str   = os.getenv("WATSONX_MODEL_ID", "ibm/granite-8b-code-instruct")
IBM_IAM_URL: str        = os.getenv("IBM_IAM_URL", "https://iam.cloud.ibm.com/identity/token")

APP_HOST: str    = os.getenv("APP_HOST", "0.0.0.0")
APP_PORT: int    = int(os.getenv("APP_PORT", "8000"))
APP_DEBUG: bool  = os.getenv("APP_DEBUG", "false").lower() == "true"
MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "50"))

# In-memory session store (replace with Redis for production)
_sessions: Dict[str, Dict] = {}

# In-memory document context store: session_id → extracted text
_doc_contexts: Dict[str, str] = {}

# In-memory IAM token cache
_iam_cache: Dict[str, Any] = {"token": None, "expires_at": 0.0}

# =============================================================================
# FastAPI application
# =============================================================================
app = FastAPI(
    title="MechMind Industrial Reliability Copilot",
    version="1.0.0",
    description="AI-powered predictive maintenance and RCA platform",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Ensure all unhandled exceptions return JSON with a detail field (not raw 500)."""
    log.error("unhandled_exception", path=str(request.url), error=str(exc), exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal server error: {type(exc).__name__}: {exc}"},
    )

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

if ASSESTS_DIR.exists():
    app.mount("/assests", StaticFiles(directory=str(ASSESTS_DIR)), name="assests")

# =============================================================================
# Pydantic models
# =============================================================================
class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant|system)$")
    content: str


class ChatRequest(BaseModel):
    session_id: str
    message: str
    history: Optional[List[ChatMessage]] = []
    telemetry: Optional[Dict[str, Any]] = None


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    is_loto_alert: bool = False
    confidence: Optional[int] = None
    timestamp: str


class TelemetryData(BaseModel):
    asset_id: str
    asset_name: str
    vibration_rms: Optional[float] = None      # mm/s
    bearing_temp: Optional[float] = None        # °C above ambient
    motor_current_a: Optional[float] = None
    motor_current_b: Optional[float] = None
    motor_current_c: Optional[float] = None
    oil_viscosity_deviation: Optional[float] = None  # %
    runtime_hours: Optional[float] = None
    last_maintenance_days: Optional[int] = None
    notes: Optional[str] = None


class SessionCreateResponse(BaseModel):
    session_id: str
    created_at: str


# =============================================================================
# IBM IAM – token acquisition with caching and retry
# =============================================================================
@retry(
    retry=retry_if_exception_type(httpx.RequestError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
)
async def _fetch_iam_token() -> tuple:
    """Fetch a fresh IAM bearer token from IBM Cloud.
    Returns (access_token: str, expires_in: float).
    """
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            IBM_IAM_URL,
            data={
                "grant_type": "urn:ibm:params:oauth:grant-type:apikey",
                "apikey": IBM_API_KEY,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        resp.raise_for_status()
        payload = resp.json()
        access_token = payload["access_token"]
        expires_in = float(payload.get("expires_in", 3600))
        return access_token, expires_in


async def get_iam_token() -> str:
    """Return a valid cached IAM token, refreshing 60 s before expiry."""
    now = time.time()
    if _iam_cache["token"] and now < _iam_cache["expires_at"] - 60:
        return _iam_cache["token"]

    token, expires_in = await _fetch_iam_token()
    _iam_cache["token"] = token
    _iam_cache["expires_at"] = now + expires_in
    log.info("iam_token_refreshed", expires_in=expires_in)
    return token


# =============================================================================
# IBM watsonx.ai – chat invocation
# =============================================================================
async def invoke_watsonx_model(
    user_message: str,
    history: List[Dict],
    doc_context: str = "",
    telemetry_context: str = "",
) -> str:
    """
    Call IBM watsonx.ai text generation via the REST API.

    Endpoint:
        POST {WATSONX_URL}/ml/v1/text/chat?version=2024-05-31
    Auth:
        Authorization: Bearer <iam_token>
    Body:
        model_id, project_id, messages[], parameters{}
    """
    if not IBM_API_KEY or not WATSONX_PROJECT_ID or not WATSONX_URL:
        return (
            "⚠️ **Configuration Error** — IBM watsonx.ai credentials are not configured. "
            "Please set IBM_API_KEY, WATSONX_PROJECT_ID, WATSONX_URL, and "
            "WATSONX_MODEL_ID in your .env file."
        )

    token = await get_iam_token()

    # ── Build messages array (system + history + enriched user turn) ─────────
    # watsonx.ai /ml/v1/text/chat accepts the full OpenAI-compatible messages
    # array including the "system" role — use it properly here.
    system_content = AGENT_INSTRUCTIONS.strip()
    if doc_context:
        system_content += (
            "\n\n## Uploaded OEM Documentation\n"
            + doc_context[:12000]
        )
    if telemetry_context:
        system_content += (
            "\n\n## Live Telemetry Readings\n"
            + telemetry_context
        )

    messages: list[dict] = [{"role": "system", "content": system_content}]

    # Append last 10 turns of history
    for h in history[-10:]:
        role = h.get("role", "")
        if role in ("user", "assistant"):
            messages.append({"role": role, "content": h["content"]})

    # Append the current user question
    messages.append({"role": "user", "content": user_message})

    # ── Build request ─────────────────────────────────────────────────────────
    # Correct watsonx.ai endpoint:
    #   https://<region>.ml.cloud.ibm.com/ml/v1/text/chat?version=2024-05-31
    #
    # Common mistake: WATSONX_URL still set to an Orchestrate URL.
    # Valid examples:
    #   https://us-south.ml.cloud.ibm.com
    #   https://eu-de.ml.cloud.ibm.com
    #   https://au-syd.ml.cloud.ibm.com
    #   https://jp-tok.ml.cloud.ibm.com
    # Detect wrong URLs before making the request so the error is actionable.
    # Valid base: https://<region>.ml.cloud.ibm.com  (no path, no trailing slash)
    _url_clean = WATSONX_URL.rstrip("/")
    _bad_domains = [
        ("watson-orchestrate", "a watsonx Orchestrate instance URL"),
        ("orchestrate",        "a watsonx Orchestrate instance URL"),
        ("dai.cloud.ibm.com",  "the watsonx.ai Studio/UI URL (dai = Data & AI portal)"),
        ("dataplatform",       "the Watson Studio data-platform URL"),
    ]
    for _fragment, _label in _bad_domains:
        if _fragment in _url_clean.lower():
            return (
                f"⚠️ **Configuration Error** — `WATSONX_URL` is set to {_label}.\n\n"
                f"Current value: `{_url_clean}`\n\n"
                "**Fix:** set `WATSONX_URL` to your regional **ML inference** endpoint:\n"
                "- `https://au-syd.ml.cloud.ibm.com`  ← your region\n"
                "- `https://us-south.ml.cloud.ibm.com`\n"
                "- `https://eu-de.ml.cloud.ibm.com`\n"
                "- `https://jp-tok.ml.cloud.ibm.com`\n\n"
                "**How to find it:** IBM Cloud → your watsonx.ai project → "
                "**Manage** tab → **General** → copy the **API endpoint URL** "
                "(it contains `.ml.cloud.ibm.com`)."
            )
    if "ml.cloud.ibm.com" not in _url_clean:
        return (
            f"⚠️ **Configuration Error** — `WATSONX_URL` does not look like a watsonx.ai ML endpoint.\n\n"
            f"Current value: `{_url_clean}`\n\n"
            "Expected format: `https://<region>.ml.cloud.ibm.com`\n"
            "Your region appears to be `au-syd`, so use: `https://au-syd.ml.cloud.ibm.com`"
        )

    url = f"{_url_clean}/ml/v1/text/chat?version=2024-05-31"

    payload = {
        "model_id": WATSONX_MODEL_ID,
        "project_id": WATSONX_PROJECT_ID,
        "messages": messages,
        "parameters": {
            "max_new_tokens": 2048,
            "temperature": 0.2,        # low temp = factual, consistent
            "top_p": 0.9,
            "repetition_penalty": 1.05,
        },
    }

    log.info(
        "watsonx_request",
        url=url,
        model_id=WATSONX_MODEL_ID,
        project_id=WATSONX_PROJECT_ID,
        msg_count=len(messages),
    )

    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(
            url,
            json=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )

    if resp.status_code == 401:
        _iam_cache["expires_at"] = 0.0  # force token refresh on next call
        log.warning("watsonx_401", body=resp.text[:500])

    if not resp.is_success:
        # Print the full body to stdout so it's always readable in the terminal
        # without needing to parse structlog output.
        print(
            f"\n[MechMind] watsonx.ai {resp.status_code} error\n"
            f"  URL     : {url}\n"
            f"  model_id: {WATSONX_MODEL_ID}\n"
            f"  project : {WATSONX_PROJECT_ID}\n"
            f"  body    : {resp.text}\n"
        )
        log.error(
            "watsonx_error",
            status=resp.status_code,
            url=url,
            model_id=WATSONX_MODEL_ID,
            project_id=WATSONX_PROJECT_ID,
            body=resp.text[:2000],
        )
        resp.raise_for_status()

    data = resp.json()
    log.debug("watsonx_response_keys", keys=list(data.keys()))

    # ── Parse response ────────────────────────────────────────────────────────
    # watsonx.ai /ml/v1/text/chat returns OpenAI-compatible choices[] array.
    # {
    #   "choices": [{ "message": { "role": "assistant", "content": "..." } }],
    #   "model_id": "...",
    #   "created": ...,
    #   ...
    # }
    try:
        reply = data["choices"][0]["message"]["content"]
        if reply:
            return reply
    except (KeyError, IndexError):
        pass

    # Fallback: some versions nest under "results"
    results = data.get("results") or []
    if results:
        generated = results[0].get("generated_text", "")
        if generated:
            return generated

    log.warning("watsonx_unparseable_response", data=str(data)[:500])
    return str(data)


# =============================================================================
# Document parsing helpers
# =============================================================================
def _extract_pdf(data: bytes) -> str:
    if not PDF_SUPPORT:
        return "[PDF parsing unavailable — install PyMuPDF]"
    doc = fitz.open(stream=data, filetype="pdf")
    pages = [page.get_text() for page in doc]
    return "\n".join(pages)


def _extract_docx(data: bytes) -> str:
    if not DOCX_SUPPORT:
        return "[DOCX parsing unavailable — install python-docx]"
    doc = DocxDocument(io.BytesIO(data))
    return "\n".join(p.text for p in doc.paragraphs)


def _extract_csv(data: bytes) -> str:
    if not PANDAS_SUPPORT:
        return data.decode("utf-8", errors="replace")
    df = pd.read_csv(io.BytesIO(data))
    return df.to_markdown(index=False)


def _extract_xlsx(data: bytes) -> str:
    if not PANDAS_SUPPORT:
        return "[Excel parsing unavailable — install pandas + openpyxl]"
    xl = pd.ExcelFile(io.BytesIO(data))
    parts = []
    for sheet in xl.sheet_names:
        df = xl.parse(sheet)
        parts.append(f"## Sheet: {sheet}\n{df.to_markdown(index=False)}")
    return "\n\n".join(parts)


def extract_text(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    extractors = {
        ".pdf": _extract_pdf,
        ".docx": _extract_docx,
        ".doc": _extract_docx,
        ".csv": _extract_csv,
        ".xlsx": _extract_xlsx,
        ".xls": _extract_xlsx,
        ".txt": lambda d: d.decode("utf-8", errors="replace"),
        ".md": lambda d: d.decode("utf-8", errors="replace"),
    }
    extractor = extractors.get(ext)
    if extractor:
        return extractor(data)
    return f"[Unsupported file type: {ext}]"


# =============================================================================
# Telemetry evaluation helpers
# =============================================================================
def evaluate_telemetry(t: TelemetryData) -> tuple[str, bool]:
    """
    Evaluate telemetry against industry thresholds.
    Returns (formatted_context_string, is_critical_flag).
    """
    lines = [f"Asset: {t.asset_id} — {t.asset_name}"]
    is_critical = False

    if t.vibration_rms is not None:
        v = t.vibration_rms
        if v > 11.2:
            status = "🔴 UNACCEPTABLE — IMMEDIATE SHUTDOWN REQUIRED"
            is_critical = True
        elif v > 4.5:
            status = "🟠 UNSATISFACTORY — Schedule inspection"
        elif v > 2.3:
            status = "🟡 SATISFACTORY — Monitor closely"
        else:
            status = "🟢 GOOD"
        lines.append(f"  Vibration RMS: {v} mm/s → {status}")

    if t.bearing_temp is not None:
        bt = t.bearing_temp
        if bt > 80:
            status = "🔴 CRITICAL — IMMEDIATE SHUTDOWN"
            is_critical = True
        elif bt > 60:
            status = "🟠 WARNING — Plan maintenance within 72 hours"
        elif bt > 40:
            status = "🟡 CAUTION — Increase monitoring frequency"
        else:
            status = "🟢 NORMAL"
        lines.append(f"  Bearing Temp (above ambient): {bt}°C → {status}")

    if t.oil_viscosity_deviation is not None:
        ov = abs(t.oil_viscosity_deviation)
        if ov > 20:
            status = "🔴 REPLACE — Schedule oil change immediately"
        elif ov > 10:
            status = "🟡 MONITOR — Trending toward replacement"
        else:
            status = "🟢 ACCEPTABLE"
        lines.append(f"  Oil Viscosity Deviation: {t.oil_viscosity_deviation:+.1f}% → {status}")

    if all(v is not None for v in [t.motor_current_a, t.motor_current_b, t.motor_current_c]):
        avg = (t.motor_current_a + t.motor_current_b + t.motor_current_c) / 3
        if avg > 0:
            imbalance = (
                max(
                    abs(t.motor_current_a - avg),
                    abs(t.motor_current_b - avg),
                    abs(t.motor_current_c - avg),
                )
                / avg
                * 100
            )
            if imbalance > 2:
                status = "🔴 CRITICAL — Check winding insulation"
                is_critical = True
            elif imbalance > 1:
                status = "🟠 INVESTIGATE — Increasing trend"
            else:
                status = "🟢 BALANCED"
            lines.append(
                f"  Motor Current (A/B/C): {t.motor_current_a}/{t.motor_current_b}/{t.motor_current_c} A"
                f" | Imbalance: {imbalance:.2f}% → {status}"
            )

    if t.runtime_hours is not None:
        lines.append(f"  Runtime Hours: {t.runtime_hours:,.0f} h")
    if t.last_maintenance_days is not None:
        lines.append(f"  Days Since Last Maintenance: {t.last_maintenance_days}")
    if t.notes:
        lines.append(f"  Operator Notes: {t.notes}")

    return "\n".join(lines), is_critical


def detect_loto_trigger(text: str) -> bool:
    """Return True if the agent reply contains a LOTO safety mandate."""
    triggers = [
        "⚠️ CRITICAL SAFETY MANDATE",
        "CRITICAL SAFETY MANDATE",
        "LOTO",
        "LOCKOUT/TAGOUT",
        "LOCKOUT TAGOUT",
        "IMMEDIATE SHUTDOWN",
    ]
    upper = text.upper()
    return any(t.upper() in upper for t in triggers)


def extract_confidence(text: str) -> Optional[int]:
    """Parse the confidence score from the agent reply."""
    import re
    match = re.search(r"Analysis Confidence:\s*(\d+)%", text, re.IGNORECASE)
    return int(match.group(1)) if match else None


# =============================================================================
# API routes
# =============================================================================
@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    """Serve the single-page frontend."""
    html_path = STATIC_DIR / "index.html"
    if html_path.exists():
        return HTMLResponse(html_path.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>MechMind</h1><p>Frontend not found. Place index.html in static/</p>")


@app.post("/api/session", response_model=SessionCreateResponse)
async def create_session():
    """Create a new chat session."""
    sid = str(uuid.uuid4())
    _sessions[sid] = {
        "id": sid,
        "created_at": datetime.utcnow().isoformat(),
        "history": [],
    }
    return SessionCreateResponse(session_id=sid, created_at=_sessions[sid]["created_at"])


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """Main chat endpoint — invokes IBM watsonx.ai text generation."""
    # Auto-create session if it doesn't exist
    if req.session_id not in _sessions:
        _sessions[req.session_id] = {"id": req.session_id, "history": []}

    session = _sessions[req.session_id]
    doc_context = _doc_contexts.get(req.session_id, "")

    # Build telemetry context string if telemetry payload was submitted
    telemetry_context = ""
    is_critical_telemetry = False
    if req.telemetry:
        try:
            t = TelemetryData(**req.telemetry)
            telemetry_context, is_critical_telemetry = evaluate_telemetry(t)
        except Exception as exc:
            log.warning("telemetry_parse_error", error=str(exc))

    # Enrich message with critical telemetry warning
    user_message = req.message
    if is_critical_telemetry:
        user_message = (
            "⚠️ CRITICAL SAFETY MANDATE — Critical telemetry thresholds exceeded. "
            + user_message
        )

    # Build history for context
    history = [{"role": m.role, "content": m.content} for m in (req.history or [])]

    # Invoke watsonx.ai — catch all errors and return readable JSON detail
    try:
        reply = await invoke_watsonx_model(
            user_message=user_message,
            history=session["history"] + history,
            doc_context=doc_context,
            telemetry_context=telemetry_context,
        )
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        body = exc.response.text[:600]
        log.error("watsonx_http_error", status=status, body=body)
        hints = {
            401: "IAM token rejected — check IBM_API_KEY in .env",
            403: "Forbidden — verify WATSONX_PROJECT_ID and IAM permissions",
            404: "Model or endpoint not found — verify WATSONX_URL and WATSONX_MODEL_ID",
            429: "Rate limit exceeded — reduce request frequency",
        }
        hint = hints.get(status, "Check WATSONX_URL, WATSONX_PROJECT_ID, and WATSONX_MODEL_ID")
        raise HTTPException(
            status_code=502,
            detail=f"watsonx.ai HTTP {status}: {hint} | Response: {body}",
        )
    except httpx.RequestError as exc:
        log.error("watsonx_connection_error", error=str(exc))
        raise HTTPException(
            status_code=503,
            detail=f"Cannot reach watsonx.ai ({exc}). Verify WATSONX_URL is reachable.",
        )
    except Exception as exc:
        log.error("watsonx_unexpected_error", error=str(exc), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"watsonx.ai invocation failed: {type(exc).__name__}: {exc}",
        )

    # Persist turn to session history
    session["history"].append({"role": "user", "content": user_message})
    session["history"].append({"role": "assistant", "content": reply})
    # Keep history bounded to last 20 turns (40 messages)
    session["history"] = session["history"][-40:]

    is_loto = detect_loto_trigger(reply) or is_critical_telemetry
    confidence = extract_confidence(reply)

    return ChatResponse(
        session_id=req.session_id,
        reply=reply,
        is_loto_alert=is_loto,
        confidence=confidence,
        timestamp=datetime.utcnow().isoformat(),
    )


@app.post("/api/upload")
async def upload_document(
    session_id: str = Form(...),
    file: UploadFile = File(...),
):
    """Upload an OEM document (PDF, DOCX, CSV, XLSX, TXT) for agent context."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    allowed = {".pdf", ".docx", ".doc", ".csv", ".xlsx", ".xls", ".txt", ".md"}
    ext = Path(file.filename).suffix.lower()
    if ext not in allowed:
        raise HTTPException(
            status_code=415,
            detail=f"File type {ext} not supported. Allowed: {', '.join(allowed)}",
        )

    data = await file.read()
    size_mb = len(data) / (1024 * 1024)
    if size_mb > MAX_UPLOAD_MB:
        raise HTTPException(
            status_code=413,
            detail=f"File too large ({size_mb:.1f} MB). Maximum: {MAX_UPLOAD_MB} MB",
        )

    try:
        text = extract_text(file.filename, data)
    except Exception as exc:
        log.error("document_parse_error", filename=file.filename, error=str(exc))
        raise HTTPException(
            status_code=422,
            detail=f"Failed to parse '{file.filename}': {type(exc).__name__}: {exc}",
        )
    _doc_contexts[session_id] = text

    log.info(
        "document_uploaded",
        session_id=session_id,
        filename=file.filename,
        size_mb=round(size_mb, 2),
        chars_extracted=len(text),
    )

    return {
        "filename": file.filename,
        "size_mb": round(size_mb, 3),
        "chars_extracted": len(text),
        "status": "ready",
        "message": f"Document '{file.filename}' processed. Context loaded for your session.",
    }


@app.post("/api/telemetry/analyze")
async def analyze_telemetry(data: TelemetryData, session_id: str = "default"):
    """Standalone telemetry evaluation endpoint (no agent call)."""
    context, is_critical = evaluate_telemetry(data)
    return {
        "asset_id": data.asset_id,
        "summary": context,
        "is_critical": is_critical,
        "evaluated_at": datetime.utcnow().isoformat(),
    }


@app.delete("/api/session/{session_id}")
async def clear_session(session_id: str):
    """Clear session history and document context."""
    _sessions.pop(session_id, None)
    _doc_contexts.pop(session_id, None)
    return {"status": "cleared", "session_id": session_id}


@app.get("/api/health")
async def health_check():
    """Liveness probe endpoint."""
    configured = all([IBM_API_KEY, WATSONX_PROJECT_ID, WATSONX_URL, WATSONX_MODEL_ID])
    return {
        "status": "healthy",
        "configured": configured,
        "model_id": WATSONX_MODEL_ID if configured else None,
        "pdf_support": PDF_SUPPORT,
        "docx_support": DOCX_SUPPORT,
        "pandas_support": PANDAS_SUPPORT,
        "timestamp": datetime.utcnow().isoformat(),
    }


# =============================================================================
# Entry point
# =============================================================================
if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.DEBUG if APP_DEBUG else logging.INFO)

    # ── Startup config summary ────────────────────────────────────────────────
    # Print resolved values at boot so misconfiguration is immediately visible.
    print("\n" + "-" * 60)
    print("  MechMind - IBM watsonx.ai Configuration")
    print("-" * 60)
    print(f"  IBM_API_KEY       : {'[OK] set (' + IBM_API_KEY[:8] + '...)' if IBM_API_KEY else '[!!] NOT SET'}")
    print(f"  WATSONX_URL       : {WATSONX_URL or '[!!] NOT SET'}")
    print(f"  WATSONX_PROJECT_ID: {WATSONX_PROJECT_ID or '[!!] NOT SET'}")
    print(f"  WATSONX_MODEL_ID  : {WATSONX_MODEL_ID or '[!!] NOT SET'}")
    full_url = f"{WATSONX_URL}/ml/v1/text/chat?version=2024-05-31"
    print(f"  Inference URL     : {full_url}")
    ok = all([IBM_API_KEY, WATSONX_URL, WATSONX_PROJECT_ID, WATSONX_MODEL_ID])
    print(f"  Status            : {'[OK] All credentials present' if ok else '[!!] INCOMPLETE - chat will fail'}")
    print("-" * 60 + "\n")

    log.info("mechmind_starting", host=APP_HOST, port=APP_PORT, debug=APP_DEBUG)

    uvicorn.run(
        "main:app",
        host=APP_HOST,
        port=APP_PORT,
        reload=APP_DEBUG,
        log_level="debug" if APP_DEBUG else "info",
    )
