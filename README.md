# MechMind — AI-Powered Industrial Reliability Copilot

> Built with **Python FastAPI** · **IBM watsonx.ai (Granite-8b)** · **Modern Slate-Dark UI**

[![GitHub](https://img.shields.io/badge/GitHub-MechMind-blue?logo=github)](https://github.com/MJ-Meet/MechMind)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue?logo=python)](https://python.org)
[![IBM watsonx.ai](https://img.shields.io/badge/IBM-watsonx.ai-blue?logo=ibm)](https://www.ibm.com/products/watsonx-ai)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110-green?logo=fastapi)](https://fastapi.tiangolo.com)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-Vercel-black?logo=vercel)](https://mech-mind-agent.vercel.app/)

> 🚀 **Live Demo**: [https://mech-mind-agent.vercel.app/](https://mech-mind-agent.vercel.app/)

> 📦 **Original Repository**: [MJ-Meet/Mech-Mind-Agent](https://github.com/MJ-Meet/Mech-Mind-Agent) — This repo (`MechMind`) is the primary and latest version, consolidating all updates from the original.

---

## Table of Contents
1. [Project Structure](#project-structure)
2. [Prerequisites](#prerequisites)
3. [IBM Cloud Setup](#ibm-cloud-setup)
4. [Local Development](#local-development)
5. [Environment Variables](#environment-variables)
6. [AGENT_INSTRUCTIONS Customization](#agent_instructions-customization)
7. [API Reference](#api-reference)
8. [Docker Deployment](#docker-deployment)
9. [IBM Code Engine Deployment](#ibm-code-engine-deployment)
10. [Security Checklist](#security-checklist)

---

## Project Structure

```
mechmind/
├── main.py                  # FastAPI application + AGENT_INSTRUCTIONS
├── requirements.txt         # Python dependencies
├── .env.example             # Environment variable template
├── .env                     # Your secrets (never commit this)
├── Dockerfile               # Container build
├── static/
│   └── index.html           # Single-page frontend (Slate-Dark Theme)
├── assests/
│   └── MechMind Logo.png    # Custom brand assets (mounted static folder)
└── docs/                    # Uploaded OEM documents (session-scoped, auto-cleared)
```

---

## Prerequisites

| Tool | Version |
|------|---------|
| Python | ≥ 3.11 |
| pip | ≥ 23 |
| IBM Cloud account | — |
| watsonx.ai Project | — |
| (Optional) Docker | ≥ 24 |

---

## IBM Cloud Setup

### Step 1 — Create an IBM Cloud API Key
```
IBM Cloud Console → Manage → Access (IAM) → API keys → Create
```
Copy the key immediately — it is only shown once.

### Step 2 — Provision watsonx.ai and Create a Project
1. In IBM Cloud Catalog, search and provision **watsonx.ai**.
2. Open the watsonx.ai console and create a new project.
3. Note the **Project ID** under the **Manage** tab → **General** panel.

### Step 3 — Get the Regional ML Endpoint URL
Find your regional watsonx.ai inference endpoint. Standard regional endpoints:
* **AU Sydney**: `https://au-syd.ml.cloud.ibm.com`
* **US South**: `https://us-south.ml.cloud.ibm.com`
* **EU Germany**: `https://eu-de.ml.cloud.ibm.com`
* **JP Tokyo**: `https://jp-tok.ml.cloud.ibm.com`

---

## Local Development

### 1. Clone / download the project
```bash
cd mechmind
```

### 2. Create and activate a virtual environment
```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure environment
```bash
cp .env.example .env
```

Edit `.env` with your real values:
```env
IBM_API_KEY=your_api_key
WATSONX_URL=https://au-syd.ml.cloud.ibm.com
WATSONX_PROJECT_ID=your_project_id
WATSONX_MODEL_ID=meta-llama/llama-3-3-70b-instruct
```

### 5. Run the server
```bash
python main.py
```

### 6. Open in browser
```
http://localhost:8000
```

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `IBM_API_KEY` | ✅ | IBM Cloud API key for IAM authentication |
| `WATSONX_URL` | ✅ | Regional ML inference endpoint URL |
| `WATSONX_PROJECT_ID` | ✅ | Your watsonx.ai project ID |
| `WATSONX_MODEL_ID` | — | Model ID to use for chat (default: `meta-llama/llama-3-3-70b-instruct`) |
| `IBM_IAM_URL` | — | IAM token endpoint (default: `https://iam.cloud.ibm.com/identity/token`) |
| `APP_HOST` | — | Server bind address (default: `0.0.0.0`) |
| `APP_PORT` | — | Server port (default: `8000`) |
| `APP_DEBUG` | — | Enable hot-reload & debug logging (default: `false`) |
| `SECRET_KEY` | — | 256-bit random secret for session signing |
| `MAX_UPLOAD_SIZE_MB` | — | Maximum document upload size in MB (default: `50`) |

---

## AGENT_INSTRUCTIONS Customization

Open `main.py` and locate the `AGENT_INSTRUCTIONS` string at the top of the file.
You can edit any section without touching application logic:

```python
AGENT_INSTRUCTIONS = """
# IDENTITY & TONE
# ─────────────────
# Modify the agent's persona, formality level, and unit preferences here.

# ANTI-HALLUCINATION GUARDRAILS
# ──────────────────────────────
# Add or remove rules about what the agent must cite before stating facts.

# OPERATIONAL CONSTRAINTS
# ───────────────────────
# Restrict or expand the topic scope (e.g., add "hydraulics" or "HVAC").

# INDUSTRY-SPECIFIC THRESHOLDS
# ─────────────────────────────
# Update ISO/OEM vibration, temperature, and current limits for your equipment.

# OUTPUT STRUCTURE
# ─────────────────
# Change the markdown template for RCA, PM plans, and telemetry summaries.
"""
```

---

## API Reference

### `POST /api/session`
Create a new chat session.
```json
Response: { "session_id": "uuid", "created_at": "ISO-8601" }
```

### `POST /api/chat`
Send a message to the watsonx agent.
```json
Request:
{
  "session_id": "uuid",
  "message": "Perform an RCA for PUMP-101",
  "history": [],
  "telemetry": { ... }
}

Response:
{
  "session_id": "uuid",
  "reply": "## 🔍 Root Cause Analysis\n...",
  "pdf_export_url": "/api/export/report-uuid.pdf",
  "is_loto_alert": false,
  "confidence": 87,
  "timestamp": "ISO-8601"
}
```

### `POST /api/upload`
Upload an OEM document (multipart/form-data).
```
Fields:
  session_id  (string)
  file        (binary — PDF, DOCX, CSV, XLSX, TXT)
```

### `DELETE /api/session/{session_id}`
Clear session history and document context.

### `GET /api/health`
Liveness probe — returns credential configuration status.

---

## Docker Deployment

```bash
# Build
docker build -t mechmind:latest .

# Run (pass env file)
docker run -p 8000:8000 --env-file .env mechmind:latest
```

---

## IBM Code Engine Deployment

```bash
# Authenticate
ibmcloud login --apikey $IBM_CLOUD_API_KEY
ibmcloud ce project select --name my-project

# Create secrets from .env
ibmcloud ce secret create --name mechmind-secrets \
  --from-env-file .env

# Deploy as a Code Engine application
ibmcloud ce application create \
  --name mechmind \
  --image de.icr.io/my-namespace/mechmind:latest \
  --env-from-secret mechmind-secrets \
  --port 8000 \
  --min-scale 1 \
  --max-scale 5
```

---

## Security Checklist

- [ ] Never commit `.env` to source control — it is listed in `.gitignore`
- [ ] Rotate IBM Cloud API keys every 90 days via IAM
- [ ] Set `APP_DEBUG=false` in production
- [ ] Use HTTPS termination at the load balancer or reverse proxy
- [ ] Replace the in-memory `_sessions` store with Redis for multi-instance deployments
- [ ] Configure CORS `allow_origins` to your specific frontend domain (not `*`) in production
- [ ] Set `SECRET_KEY` to a cryptographically random 256-bit value
- [ ] Limit document upload to authenticated users

---

## Architecture Overview

```
Browser (index.html)
    │
    │  HTTP / REST
    ▼
FastAPI (main.py)
    │
    ├─► IBM IAM  ───────────► Bearer Token (cached, auto-refreshed)
    │
    ├─► watsonx.ai ML API ──► Foundation Model (text/chat endpoint)
    │       └── /ml/v1/text/chat
    │
    ├─► Document Parser (PyMuPDF / python-docx / pandas)
    │       └── Extracted text → _doc_contexts[session_id]
    │
    └─► Telemetry Evaluator
            └── ISO 10816/20816 threshold checks → is_loto_alert flag
```

---

*MechMind v1.1 — Built for IBM watsonx.ai Foundation Models*
