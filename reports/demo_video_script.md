# Demo Video Recording Script (With Personal Voiceover Guide)

> **Important Note:** FlytBase requires a screen recording with **your own voiceover** explaining your solution. Record your screen while running the Streamlit app (`python -m streamlit run app.py`) and follow the 6–8 minute narration cues below.

---

### Scene 1: Introduction & Overview Dashboard (~45s)
- **Screen:** Open `Overview Dashboard` in Streamlit.
- **Voiceover:**
  > "Hello, I'm presenting my FlytBase AI Engineer assignment: the **Drone Security Analyst Agent**. The system monitors a 1000m by 1000m simulated property with 8 security zones, a docked autonomous drone, and 6 perimeter CCTV cameras. On the Overview Dashboard, we can see live KPIs, the 2D property map showing restricted zones in red, camera positions, drone telemetry trajectory, and active alerts."

### Scene 2: Live Monitoring & Scenarios 1–4 (Core Assignment) (~90s)
- **Screen:** Navigate to `Live Monitoring Simulation`, click **Run All 8 Scenarios (Fresh Demo)** (or run Scenarios 1–4 individually), then switch to `Drone Telemetry` and `Video Frames & Object Analysis`.
- **Voiceover:**
  > "Next, let's inspect the core pipeline. In Scenarios 1 and 2, a blue Ford F150 pickup enters the Main Gate at 10:00 AM and returns at 2:00 PM. In Scenario 3, a person walks near the Warehouse, and in Scenario 4, someone enters the Restricted Warehouse Zone at midnight. On the Drone Telemetry page, we see altitude, speed, and battery curves anchored to each zone. Under Video Frames & Object Analysis, each frame is clearly tagged as `SIMULATED VLM`—and we also provide an optional toggle for Hugging Face BLIP captioning, which we selected over CLIP because BLIP generates open-ended descriptions rather than fixed-label scores. Notice the 1-sentence video summary at the top."

### Scene 3: Frame-by-Frame Indexing & Security Alerts (~60s)
- **Screen:** Navigate to `Event History & Frame Indexing`, click **Show all blue truck events**, then switch to `Security Alerts`.
- **Voiceover:**
  > "All frames and structured events are stored in SQLite with B-tree indexes and an FTS5 full-text search index. Clicking 'Show all blue truck events' instantly retrieves both the 10 AM and 2 PM sightings with their timestamps, attributes, and tracking ID `Vehicle-001`. On the Security Alerts page, our configurable rule engine triggers a `MEDIUM` repeated-vehicle alert for the truck, and `CRITICAL` + `HIGH` alerts for the midnight restricted-area entry."

### Scene 4: CCTV Integration, Parallel Investigation & Priority Dispatch (~90s)
- **Screen:** Navigate to `CCTV & Parallel Dispatch`, highlight the 6 cameras, the concurrent Gantt timeline, and Scenario 5 / 6 outputs.
- **Voiceover:**
  > "Beyond the core requirements, I built a CCTV-integrated intelligent drone dispatch extension. When a CCTV camera detects suspicious activity, our `ParallelIncidentManager` uses a Python `ThreadPoolExecutor` to run CCTV footage analysis and drone readiness preparation concurrently rather than waiting sequentially—you can see their overlapping timestamps in the timeline chart. In Scenario 5, Camera 5 detects a restricted-area breach at the same moment Camera 1 flags ordinary activity at the gate; our dispatcher prioritizes Camera 5 and dispatches the drone there first."

### Scene 5: Drone Object Tracking & Lost-Target Search (~60s)
- **Screen:** Navigate to `Object Tracking & Reports`, show Scenario 7 (`TRACKED_AND_RESOLVED`) and Scenario 8 (`TARGET_LOST_SEARCH_TERMINATED`).
- **Voiceover:**
  > "Once the drone arrives on scene, it tracks targets inside property boundaries using anonymous IDs like `Person-001`. In Scenario 8, when visual contact is lost, the drone performs a bounded local search around the last known coordinates. When the search is unsuccessful after the configured sweep limit, it safely terminates the search, saves the last known coordinates, notifies security personnel with a HIGH alert, and generates an investigation report."

### Scene 6: LangChain AI Security Analyst Chatbot (~60s)
- **Screen:** Navigate to `AI Security Analyst Chatbot`, click 3–4 suggested questions and ask one follow-up question (`"What objects were in the video there?"`).
- **Voiceover:**
  > "Here is the LangChain AI Security Analyst Agent. It integrates five LangChain tools over our SQLite database and supports cloud LLMs via environment variables, while working 100% offline with a local tool-routing fallback. Notice how it answers 'How many times did the blue truck enter?', 'Show restricted-area incidents', and resolves follow-up context across turns."

### Scene 7: Scalability Benchmark & Closing Summary (~45s)
- **Screen:** Navigate to `Daily Security Summary`, click **Run Scalability Benchmark** (5,000 frames), and show `pytest` results in terminal if desired.
- **Voiceover:**
  > "Finally, on the Daily Security Summary page, we can benchmark 5,000 simulated frames indexed into SQLite + FTS5 and query 'blue truck' in milliseconds. All automated pytest checks pass. For future enhancements, we could integrate real-time RTSP camera streams, multi-drone fleet coordination, and multimodal video summarization. Thank you for watching!"
