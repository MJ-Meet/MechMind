# ⚙️ MechMind: Industrial Reliability Copilot

> **IBM Cloud × watsonx Orchestrate** — An intelligent predictive maintenance assistant and rugged HMI-style dashboard built for modern manufacturing plants and industrial operators.

---

## 📋 Executive Summary
In modern manufacturing, unplanned machinery downtime is a primary driver of revenue loss and operational inefficiency. Although factories are equipped with IoT telemetry sensors (RPM, temperature, pressure, vibration), this data is often isolated from the frontline technicians.

**MechMind** bridges this gap by combining real-time quantitative telemetry with qualitative technician observations to deliver context-aware diagnostics. Powered by **IBM watsonx Orchestrate** and **IBM Granite models**, MechMind retrieves facts from verified OEM manuals (completely eliminating AI hallucinations) and acts as an active safety interceptor—automatically triggering **Lockout/Tagout (LOTO)** safety overrides when catastrophic conditions are detected.

---

## ✨ Key Features
- 🤖 **AI Chat with watsonx Orchestrate** — Conversational copilot for mechanical diagnostics, troubleshooting guides, and OEM manual lookup.
- 📊 **HMI Telemetry Dashboard** — Real-time visualization of machine sensor data (Machine ID, RPM, Temperature, Pressure) integrated directly with chat context.
- 🔒 **LOTO Safety Override System** — A critical client-side rule engine that intercepts `⚠ CRITICAL SAFETY MANDATE` strings from the agent to display full-screen safety alerts, forcing mandatory technician acknowledgment.
- 📋 **Zero-Tolerance RAG Boundaries** — Boundary guardrails that restrict the agent to verified OEM manuals and factory SOPs, preventing hallucinations and generic web-based recommendations.
- ⚙️ **Deterministic Workflow** — Formulates structured Root Cause Analyses (RCA) and sequential corrective action plans.

---

## 🛠️ Technology Stack
- **Backend**: Python (FastAPI / Uvicorn)
- **Frontend**: Vanilla JavaScript, HTML5, Modern CSS (Glassmorphism & dark HMI theme)
- **AI Orchestration**: IBM watsonx Orchestrate & Langflow
- **LLM Model**: `granite-4-h-small` (optimized for Retrieval-Augmented Generation, strict instruction-following, and multi-step reasoning)
- **Infrastructure**: IBM Cloud

---

## 📁 Repository Structure
The repository contains the project documentation, presentation resources, and configuration files for deployment:
* **`MechMind PROJECT PROBLEM STATEMENT.pdf`**: Detailed problem statement, objectives, and project challenges.
* **`MechMind Project Agentic AI PPT.pptx.pdf`**: Presentation slides detailing the architecture, technology stack, and future scope.
* **`app.json`**: Deployment metadata, environment variables, and buildpack settings.
* **`README.md`**: Project overview and documentation.

---

## ⚙️ Configuration & Environment Variables
The application requires the following environment variables to interface with the watsonx Orchestrate service:

| Variable | Description | Required |
| :--- | :--- | :--- |
| `IBM_CLOUD_API_KEY` | IBM Cloud IAM API Key used for backend authentication. | **Yes** |
| `WATSONX_ORCHESTRATE_URL` | Base URL of your watsonx Orchestrate instance. | **Yes** |
| `ORCHESTRATE_AGENT_ID` | The specific UUID for your live MechMind Agent. | **Yes** |

---

## 🚀 Future Scope
1. **AI-Driven Automation & Smart Cutting**: Adaptive machining adjusting speeds and feeds on the fly using vibration/acoustic sensor data.
2. **Digital Twins & Virtual Commissioning**: Simulating toolpaths in virtual twins to prevent crashes and eliminate material scrap.
3. **Robotics & Lights-Out Manufacturing**: Robotic arm part handling and automated guided vehicles (AGVs) allowing 24/7 dark-factory operations.
4. **Hybrid Manufacturing**: Combining additive (3D printing) and subtractive (CNC milling) capabilities in a single setup.
