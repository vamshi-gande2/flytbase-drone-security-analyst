# AI-Assisted Development Log (`AI_USAGE.md`)

This document describes how AI engineering tools (specifically **Antigravity** powered by Gemini) assisted in designing, implementing, verifying, and documenting the **FlytBase Drone Security Analyst Agent**, while preserving full engineering ownership and honest reporting.

## 1. Tools Used
- **Antigravity (Google Deepmind Agentic IDE Assistant):** Used for architecture planning, modular scaffolding, code generation, test authoring, pytest verification, and documentation formatting.

## 2. How AI Accelerated Specific Components

| Component | AI Contribution | Human / Engineering Decisions & Customizations |
| :--- | :--- | :--- |
| **System Architecture & Config** | Proposed the clean package separation (`database/`, `telemetry/`, `vision/`, `indexing/`, `alerts/`, `agent/`, `cctv/`, `drone/`, `simulation/`). | Customized property coordinates, restricted zone definitions (`Restricted Warehouse Zone`), and configurable alert thresholds in `config.py`. |
| **SQLite Schema & FTS5 Indexing** | Generated `SecurityDatabase` schema, B-tree indexes, and FTS5 virtual table queries. | Refined multi-token FTS5 prefix matching and fallback `LIKE` logic so multi-word queries like `"blue truck"` work reliably across both unit tests and 5,000-frame benchmarks. |
| **Modular VLM Abstraction** | Scaffolded `BaseVLMAnalyzer`, `SimulatedVLMAnalyzer`, and `BLIPCaptioningAnalyzer`. | Enforced strict separation between simulated outputs (`source="simulated_vlm"`) and real model predictions (`source="blip_vlm"`), ensuring zero mandatory downloads on startup. |
| **LangChain Security Agent** | Drafted `@tool` wrappers and the `SecurityAnalystAgent` class. | Built the offline deterministic tool-routing fallback and conversational follow-up context memory (`last_object`, `last_location`) so all required queries work without paid API keys. |
| **CCTV + Parallel Drone Dispatch** | Implemented `ThreadPoolExecutor` concurrent execution in `ParallelIncidentManager` and bounded tracking in `DroneObjectTracker`. | Enforced strict software-only simulation bounds (`clamp_coordinates`) and explicit lost-target search termination + security personnel notification rules. |
| **Pytest Suite & Scale Benchmark** | Generated unit and integration tests for Scenarios 1–8 and 5,000-frame indexing. | Executed the suite directly via `pytest` and verified actual pass/fail outcomes and measured timings. |

## 3. Verification Policy
All code was reviewed for correctness, security (no hardcoded API keys; `.env` excluded via `.gitignore`), and executed locally against `pytest` and Streamlit before documenting results.
