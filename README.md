# FlytBase Drone Security Analyst Agent

An AI-powered **Drone Security Analyst Agent** prototype that monitors a fixed property, ingests simulated drone telemetry and video frames, analyzes visual content via a modular Vision-Language Model (VLM) pipeline, indexes frames in SQLite with full-text search, triggers configurable security alerts, answers natural-language queries with a LangChain tool-calling agent, and extends the system with **CCTV + Parallel Intelligent Drone Dispatch & Bounded Object Tracking**.

> **Assignment Note:** This repository was built for the FlytBase AI Engineer assignment. All flight, camera, and tracking operations are software simulations inside a bounded 1000m x 1000m property perimeter—no real hardware or autonomous pursuit commands are executed.

---

## Key Features

1. **Drone Telemetry Simulation (`telemetry/simulator.py`)**: Simulates GPS/local coordinates, altitude, speed, battery, heading, and timestamps anchored to monitored property zones (`Main Gate`, `Warehouse`, `Restricted Warehouse Zone`, `Loading Bay`, `Parking Lot`, `North Perimeter`, `South Fence`, `Docking Station`).
2. **Modular VLM Video Analysis (`vision/vlm_analyzer.py`)**:
   - **Simulated Demo Mode (Default)**: Fast deterministic `SimulatedVLMAnalyzer` (`source='simulated_vlm'`) that extracts objects, attributes, and activities without requiring multi-gigabyte model downloads.
   - **Optional Real BLIP Mode**: `BLIPCaptioningAnalyzer` (`source='blip_vlm'`) wraps Hugging Face `Salesforce/blip-image-captioning-base` behind an opt-in toggle.
   - Real model predictions and simulated captions are explicitly tagged and distinguished in SQLite and the Streamlit UI.
3. **Structured Event Logging & Frame-by-Frame Indexing (`database/db.py`, `indexing/frame_indexer.py`)**:
   - Every event records `event_id`, `frame_id`, `timestamp`, `object_category`, `object_attributes`, `location`, `activity`, `description`, `source`, `confidence`, and `tracking_id`.
   - SQLite B-tree indexes on timestamps, locations, categories, activities, and tracking IDs, paired with an **FTS5** virtual index for sub-second keyword queries (e.g., *"Show all blue truck events"*).
4. **Configurable Security Alert Engine (`alerts/rules.py`, `alerts/alert_engine.py`)**:
   - Rules for restricted-area entry (`CRITICAL`), nighttime suspicious activity (`HIGH`), loitering (`MEDIUM`/`HIGH`), repeated vehicle sightings (`MEDIUM`/`HIGH`), and perimeter anomalies (`HIGH`).
5. **LangChain AI Security Analyst Agent (`agent/tools.py`, `agent/security_agent.py`)**:
   - Exposes 5 `@tool` functions (`search_historical_events`, `retrieve_indexed_frames`, `check_security_alerts`, `generate_incident_summary`, `get_investigation_status`).
   - Works **100% offline** via local LangChain tool routing and conversational context memory, with optional cloud LLM integration (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GOOGLE_API_KEY`) via environment variables.
6. **Additional Innovation — CCTV + Parallel Drone Dispatch (`cctv/`, `drone/`)**:
   - Simulates 6 property CCTV cameras (`CAM-01`..`CAM-06`).
   - On detection, creates an incident immediately and runs **CCTV footage analysis** and **drone dispatch readiness prep** in parallel (`ThreadPoolExecutor`).
   - Ranks restricted-area incidents (`CAM-05`) above ordinary suspicious activity (`CAM-01`).
   - Dispatches the simulated drone to track targets (`Person-001`, `Vehicle-001`), handles lost visual contact with a bounded search around the last known coordinates, stops safely if unsuccessful, notifies security personnel, and persists a detailed investigation report.
7. **Streamlit Security Operations Dashboard (`app.py`)**:
   - Multi-page operations console covering Overview, Live Scenarios 1–8, Drone Telemetry, VLM Frame Analysis, Event/Frame Search, Alerts, CCTV & Parallel Dispatch, Object Tracking, AI Chatbot, and Daily Summary + Scale Benchmark.

---

## Technology Stack

- **Language:** Python 3.10+ (tested on Python 3.14.5)
- **Dashboard & Charts:** Streamlit, Plotly, Pandas
- **Storage & Indexing:** SQLite3 (B-tree indexes + FTS5 full-text search)
- **Agent Framework:** LangChain (`langchain`, `langchain-core`, `langgraph`)
- **Vision & Synthetic Frames:** Pillow, OpenCV (`opencv-python-headless`), optional Hugging Face `transformers` (`Salesforce/blip-image-captioning-base`)
- **Testing & Reporting:** Pytest, FPDF2

---

## Architecture Overview

```mermaid
flowchart LR
    SIM[Drone Telemetry & Frame Sim] --> VLM[Modular VLM: Simulated / Optional BLIP]
    VLM --> IDX[Frame-by-Frame Indexer]
    IDX --> DB[(SQLite + B-Tree + FTS5)]
    IDX --> ALT[Configurable Alert Engine]
    ALT --> DB

    CCTV[6-Camera CCTV Network] --> PAR{Parallel ThreadPoolExecutor}
    PAR --> C_ANA[CCTV Footage & Priority Analysis]
    PAR --> D_PREP[Drone Readiness & Distance Check]
    C_ANA --> DISP[Intelligent Drone Dispatcher]
    D_PREP --> DISP
    DISP --> TRK[Bounded Drone Object Tracker]
    TRK --> DB

    DB --> TOOLS[LangChain @tool Suite]
    TOOLS --> AGENT[AI Security Analyst Agent]
    DB --> UI[Streamlit Security Ops Dashboard]
    AGENT --> UI
```

---

## Windows Installation & Execution

```powershell
# 1. Clone and enter project directory
cd FlytBase-Drone-Security-Analyst

# 2. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install core dependencies
python -m pip install -r requirements.txt

# 4. (Optional) Configure cloud LLM or real BLIP VLM
copy .env.example .env

# 5. Launch the Streamlit Security Dashboard
python -m streamlit run app.py

# 6. Run the automated pytest suite
python -m pytest -v
```

### Optional Real BLIP VLM Setup
By default, `ENABLE_REAL_VLM=false` so no large model weights are downloaded automatically. To enable real BLIP captioning:
1. Install `transformers` and `torch` (`pip install transformers torch`).
2. Set `ENABLE_REAL_VLM=true` in `.env` or toggle **Enable Optional Real BLIP VLM Mode** inside the dashboard's **Video Frames & Object Analysis** page.

---

## Design Decisions & Trade-offs

- **BLIP vs. CLIP:** CLIP scores images against predefined label lists (contrastive matching), whereas BLIP generates open-ended natural-language captions needed to describe unanticipated security scenes without pre-enumerating every object/activity pair.
- **SQLite + FTS5:** Zero-configuration embedded persistence with fast multi-column B-tree indexes and full-text search across thousands of frames, ideal for single-node edge/dock prototypes and Streamlit Cloud deployment.
- **Offline-First LangChain Agent:** Evaluators can test every agent capability immediately without supplying paid API keys, while environment-variable-gated LLM support enables full generative reasoning when keys are provided.

---

## Troubleshooting

- **`pip.exe` blocked by Windows Application Control:** Run `.\.venv\Scripts\python.exe -m pip install ...` and `.\.venv\Scripts\python.exe -m streamlit run app.py` instead of calling `.exe` shims directly.
- **BLIP model not loading offline:** Ensure `ENABLE_REAL_VLM=false` (default) to use the deterministic simulated VLM backend, or allow internet access once to cache `Salesforce/blip-image-captioning-base`.

---

## Documentation Artifacts

- Feature Specification: [`reports/feature_spec.md`](reports/feature_spec.md)
- Architecture Diagrams: [`reports/architecture_diagram.md`](reports/architecture_diagram.md)
- Testing Documentation: [`reports/testing_documentation.md`](reports/testing_documentation.md)
- AI Assistance Log: [`AI_USAGE.md`](AI_USAGE.md)
- Demo Recording Script: [`reports/demo_video_script.md`](reports/demo_video_script.md)
- Comprehensive PDF Report: [`reports/FlytBase_Drone_Security_Analyst_Report.pdf`](reports/FlytBase_Drone_Security_Analyst_Report.pdf)
