"""Generate the comprehensive FlytBase Drone Security Analyst PDF report using FPDF2."""

from __future__ import annotations

import sys
from pathlib import Path
from fpdf import FPDF

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config import REPORTS_DIR


class SecurityReportPDF(FPDF):
    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 6, "FlytBase AI Engineer Assignment | Drone Security Analyst Agent", align="L")
        self.cell(0, 6, f"Page {self.page_no()}", align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(203, 213, 225)
        self.line(10, 16, 200, 16)
        self.ln(3)

    def section_title(self, title: str) -> None:
        self.ln(3)
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(15, 23, 42)
        self.cell(0, 8, title, new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(37, 99, 235)
        self.line(10, self.get_y(), 70, self.get_y())
        self.ln(3)

    def body_text(self, text: str) -> None:
        self.set_font("Helvetica", "", 10)
        self.set_text_color(30, 41, 59)
        self.multi_cell(0, 5.5, text)
        self.ln(1.5)

    def bullet(self, lead: str, text: str) -> None:
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(30, 41, 59)
        self.write(5.5, f"  - {lead}: ")
        self.set_font("Helvetica", "", 10)
        self.multi_cell(0, 5.5, text)


def build_report(output_path: Path | None = None) -> Path:
    out = output_path or (REPORTS_DIR / "FlytBase_Drone_Security_Analyst_Report.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)

    pdf = SecurityReportPDF()
    pdf.set_auto_page_break(auto=True, margin=15)

    # Cover Page
    pdf.add_page()
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(0, 0, 210, 72, style="F")
    pdf.set_y(18)
    pdf.set_font("Helvetica", "B", 22)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 10, "Drone Security Analyst Agent", new_x="LMARGIN", new_y="NEXT", align="L")
    pdf.set_font("Helvetica", "", 12)
    pdf.set_text_color(148, 163, 184)
    pdf.cell(
        0,
        8,
        "FlytBase AI Engineer Assignment | Technical Report & Architecture Evaluation",
        new_x="LMARGIN",
        new_y="NEXT",
        align="L",
    )
    pdf.set_y(78)

    pdf.set_fill_color(241, 245, 249)
    pdf.set_draw_color(203, 213, 225)
    pdf.rect(10, 78, 190, 22, style="FD")
    pdf.set_xy(13, 81)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 5, "Project Submission Links", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(13)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(
        0,
        5,
        "Private GitHub Repository: https://github.com/vamshi-gande2/flytbase-drone-security-analyst (Collaborator: assignments@flytbase.com)",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_x(13)
    pdf.cell(
        0,
        5,
        "Live Deployed Dashboard: https://flytbase-drone-security-vamshi.streamlit.app/",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_y(104)

    pdf.section_title("1. Problem Understanding & Proposed Solution")
    pdf.body_text(
        "Docked security drones monitor commercial and industrial properties continuously, generating "
        "synchronized telemetry (GPS/local coordinates, altitude, speed, battery) and video feeds. "
        "Raw video alone overwhelms human operators. The Drone Security Analyst Agent solves this by "
        "turning simulated telemetry and frames into structured, searchable security intelligence: "
        "analyzing frames via a modular VLM layer, indexing every frame in SQLite, evaluating "
        "configurable security rules in real time, and exposing a LangChain tool-calling analyst for "
        "natural-language queries and daily summaries."
    )
    pdf.body_text(
        "Beyond the baseline assignment, this prototype introduces a CCTV-Integrated Parallel "
        "Intelligent Drone Dispatch & Bounded Object Tracking extension. Six simulated CCTV cameras "
        "monitor property zones; upon suspicious activity, CCTV analysis and drone readiness "
        "preparation execute concurrently via Python ThreadPoolExecutor, restricted-zone breaches "
        "preempt ordinary alerts, and the drone conducts bounded target tracking with safe lost-target "
        "search termination."
    )

    pdf.section_title("2. Key Assumptions & Simulation Boundaries")
    pdf.bullet(
        "Bounded Software Simulation",
        "All drone flights, CCTV feeds, and tracking coordinates run strictly inside a simulated "
        "1000m x 1000m property boundary (enforced by PropertyConfig.clamp_coordinates). No real "
        "hardware commands or unsafe autonomous pursuits are performed.",
    )
    pdf.bullet(
        "Dataset & Synthetic Frames",
        "Scenarios 1-8 model realistic gate entries, warehouse foot traffic, midnight restricted-area "
        "breaches, and multi-camera conflicts, paired with 640x360 Pillow-rendered HUD PNG frames.",
    )
    pdf.bullet(
        "Beginner-Friendly Local-First Execution",
        "The prototype runs completely offline on a standard Windows laptop without paid LLM keys "
        "or mandatory multi-gigabyte model downloads, while supporting optional cloud LLMs and BLIP.",
    )

    pdf.section_title("3. System Architecture & Design Decisions")
    pdf.body_text(
        "The codebase is organized into single-responsibility Python packages: database/ (SQLite + "
        "FTS5), telemetry/ (zone-aware flight state), vision/ (BaseVLMAnalyzer + synthetic frames), "
        "indexing/ (FrameIndexer), alerts/ (configurable rule engine), agent/ (LangChain @tool suite "
        "+ context memory), cctv/ (camera network + ThreadPoolExecutor incident manager), drone/ "
        "(priority dispatcher + bounded tracker), simulation/ (Scenarios 1-8 + scale benchmark), "
        "and app.py (10-view Streamlit Security Operations Dashboard)."
    )

    pdf.section_title("4. VLM Selection Justification: BLIP vs. CLIP")
    pdf.body_text(
        "We investigated CLIP and BLIP as candidate Vision-Language Models. CLIP is a dual-encoder "
        "contrastive model optimized for scoring images against a fixed list of candidate prompts. "
        "In a live security environment, enumerating every possible object, vehicle color, attire, "
        "and activity combination ahead of time is brittle. BLIP (Salesforce/blip-image-captioning-base) "
        "uses a generative encoder-decoder architecture that produces open-ended natural-language "
        "captions directly from pixels. Therefore, BLIP was selected as the real VLM backend."
    )
    pdf.body_text(
        "To guarantee zero-friction setup, SimulatedVLMAnalyzer runs by default (source='simulated_vlm', "
        "is_real_model=False) while BLIPCaptioningAnalyzer (source='blip_vlm', is_real_model=True) is "
        "strictly opt-in via ENABLE_REAL_VLM=true or the Streamlit UI toggle. All outputs explicitly "
        "display their source so simulated captions are never confused with neural predictions."
    )

    pdf.section_title("5. Frame-by-Frame Indexing & Configurable Security Rules")
    pdf.body_text(
        "Every processed frame is indexed in SQLite across two primary tables: frames (frame_id, "
        "timestamp, location, description, objects_detected, source, telemetry_id, image_path) and "
        "events (all 11 required columns including object_attributes JSON, confidence, tracking_id). "
        "Multi-column B-tree indexes accelerate timestamp/location/category filters, and an SQLite "
        "FTS5 virtual table enables sub-10ms keyword searches such as 'blue truck'."
    )
    pdf.body_text(
        "AlertEngine evaluates five configurable rules: RestrictedAreaRule (CRITICAL), "
        "NighttimeSuspiciousActivityRule (HIGH, 22:00-05:00), LoiteringRule (MEDIUM/HIGH), "
        "RepeatedVehicleRule (MEDIUM/HIGH for >=2 sightings in 24h), and PerimeterIntrusionRule (HIGH)."
    )

    pdf.section_title("6. LangChain Agent & Context Management")
    pdf.body_text(
        "SecurityAnalystAgent binds five LangChain @tool functions (search_historical_events, "
        "retrieve_indexed_frames, check_security_alerts, generate_incident_summary, and "
        "get_investigation_status) to SQLite. When OPENAI_API_KEY, ANTHROPIC_API_KEY, or "
        "GOOGLE_API_KEY is set in environment variables, it invokes a LangChain tool-calling agent. "
        "Otherwise, it runs a deterministic offline tool router paired with conversation memory "
        "(last_object, last_location, last_topic) to resolve follow-up questions like 'What objects "
        "were in the video there?' without any external API cost."
    )

    pdf.section_title("7. CCTV Innovation & Bounded Drone Tracking")
    pdf.body_text(
        "Six simulated cameras (CAM-01 Main Gate through CAM-06 South Fence) feed "
        "ParallelIncidentManager. Upon detection, ThreadPoolExecutor runs CCTV priority analysis "
        "and drone readiness checks (battery, availability, distance) concurrently. In Scenario 5, "
        "CAM-05 (Restricted Warehouse Zone, score 95 CRITICAL) preempts CAM-01 (ordinary activity, "
        "score 40 LOW/MEDIUM). Once dispatched, DroneObjectTracker assigns anonymous IDs "
        "(Person-001, Vehicle-001) and logs movement history. In Scenario 8, losing visual contact "
        "triggers up to 3 bounded search sweeps around the last known coordinates; if unsuccessful, "
        "search terminates safely, saves last_known_position, raises a HIGH security notification, "
        "and stores a detailed InvestigationReport."
    )

    pdf.section_title("8. Measured Outputs, QA Results & Scalability")
    pdf.bullet(
        "Automated Pytest Suite",
        "15 out of 15 tests PASSED in 3.23 seconds (covering telemetry, bounds, VLM tagging, "
        "11-field logging, FTS5 search, all 5 alert rules, parallel overlap, CAM-05 priority, "
        "tracking, lost-target search & reacquisition, LangChain QA, and 5,000-frame scale).",
    )
    pdf.bullet(
        "5,000-Frame Scale Benchmark",
        "Batch-inserting 5,000 frames and 5,000 events into SQLite + FTS5 took 201.54 ms; querying "
        "'blue truck' (202 matches) took 7.91 ms; querying Main Gate 08:00-14:00 (291 matches) took 7.84 ms.",
    )
    pdf.bullet(
        "Sample Agent Outputs",
        "Q: 'How many times did the blue truck enter?' -> 'The blue truck appeared 2 time(s): "
        "2026-12-02T10:00:00 at Main Gate (entering); 2026-12-02T14:00:00 at Main Gate (entering).'",
    )
    pdf.bullet(
        "Demo Video Reference",
        "The companion voiceover screen recording (guided by reports/demo_video_script.md) "
        "demonstrates Scenarios 1-8, the concurrent timeline, tracking reports, chatbot, and benchmark.",
    )

    pdf.section_title("9. Limitations, Future Work & AI-Assisted Development")
    pdf.body_text(
        "Current limitations include simulated telemetry/CCTV inputs rather than live RTSP/MAVLink "
        "feeds, single-drone dispatch (no multi-drone fleet handoff yet), and keyword/attribute-based "
        "vehicle matching instead of neural re-identification embeddings. With additional time, "
        "future enhancements would add multi-frame video summarization (VLM + temporal keyframes), "
        "CLIP/Re-ID vector similarity in ChromaDB, and live RTSP camera ingestion."
    )
    pdf.body_text(
        "AI-Assisted Workflow & Novice Learning Reflection: As a developer learning LangChain, VLM "
        "architectures, and SQLite FTS5 indexing, I used Antigravity AI to scaffold the modular "
        "package layout, write SQLite FTS5 queries, generate LangChain @tool bindings, and build "
        "comprehensive pytest coverage, while I reviewed, customized, and verified every rule "
        "threshold, simulation boundary, and UI workflow locally."
    )

    pdf.output(str(out))
    return out


if __name__ == "__main__":
    path = build_report()
    print(f"PDF generated at: {path}")
