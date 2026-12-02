# Feature Specification: Drone Security Analyst Agent

## Value Proposition to Property Owners
The **Drone Security Analyst Agent** transforms a docked security drone and perimeter CCTV network into an automated, searchable 24/7 security operations assistant. Instead of forcing guards to scrub through hours of raw video after an incident, the system automatically tags every frame, enforces configurable security rules in real time, prioritizes critical restricted-area intrusions via parallel CCTV + drone readiness evaluation, and lets property owners query historical activity in plain English (e.g., *"How many times did the blue truck enter?"*).

## Primary Requirements

1. **Automated Frame-by-Frame Understanding & Searchable Indexing**
   - Process simulated drone video frames and synchronized telemetry (`location`, `coordinates`, `altitude`, `speed`, `battery`, `timestamp`).
   - Extract structured security events (`object_category`, `object_attributes`, `activity`, `source`, `confidence`, `tracking_id`) via a modular VLM layer (`SimulatedVLMAnalyzer` default + optional Hugging Face `BLIPCaptioningAnalyzer`) and persist them in an indexed SQLite + FTS5 database for instant object, location, and time-range queries.

2. **Real-Time Configurable Security Alerting & Conversational Investigation**
   - Evaluate every event against configurable security rules (restricted-area entry, nighttime suspicious activity, person loitering, repeated vehicle sightings, perimeter anomalies) to raise prioritized alerts (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`).
   - Provide a LangChain tool-calling Security Analyst Agent with conversational context memory and an offline-capable local retrieval mode so operators can ask follow-up questions and generate daily summaries without mandatory external API keys.

3. **CCTV-Triggered Parallel Drone Dispatch & Bounded Target Tracking**
   - Integrate a 6-camera simulated CCTV network that immediately spawns an incident upon detection, executes CCTV analysis and drone readiness preparation concurrently (`ThreadPoolExecutor`), prioritizes restricted zones over ordinary activity, dispatches the drone for bounded target tracking (`Person-001` / `Vehicle-001`), and safely terminates lost-target searches while notifying security personnel with the last known coordinates.
