# System Architecture Diagrams

## 1. End-to-End Drone & CCTV Security Analyst Architecture

```mermaid
flowchart TB
    subgraph Telemetry_and_Vision["1. Telemetry & Video Ingestion"]
        TEL["Telemetry Simulator<br/>(Coordinates, Altitude, Speed, Battery, Zone)"]
        IMG["Synthetic Frame Renderer<br/>(640x360 Annotated PNG HUD)"]
        VLM["Modular VLM Analyzer<br/>(SimulatedVLMAnalyzer / Optional BLIP)"]
        TEL --> IMG
        IMG --> VLM
    end

    subgraph Storage_and_Indexing["2. Storage & Frame-by-Frame Indexing"]
        IDX["FrameIndexer<br/>(Frame + Structured Event Logger)"]
        SQL[("SQLite Database<br/>B-Tree Indexes + FTS5 Full-Text Index")]
        IDX --> SQL
    end

    subgraph Alerting["3. Configurable Security Alert Engine"]
        RULES["Rules: RestrictedArea, Nighttime,<br/>Loitering, RepeatedVehicle, Perimeter"]
        RULES --> SQL
    end

    subgraph Innovation["4. CCTV + Parallel Intelligent Drone Dispatch"]
        CAM["6 Simulated CCTV Cameras<br/>(CAM-01 to CAM-06)"]
        PAR["Parallel ThreadPoolExecutor"]
        CANA["CCTV Analysis & Priority Scoring<br/>(Restricted Zone Preempts Ordinary)"]
        DPREP["Drone Readiness & Distance Check"]
        DISP["Drone Dispatcher<br/>(Mission Acceptance & Transit)"]
        TRK["Bounded Object Tracker<br/>(Person-001 / Lost-Target Search)"]

        CAM --> PAR
        PAR --> CANA
        PAR --> DPREP
        CANA --> DISP
        DPREP --> DISP
        DISP --> TRK
        TRK --> SQL
    end

    subgraph Analyst_and_UI["5. AI Security Analyst & Operations UI"]
        TOOLS["LangChain @tool Suite<br/>(Events, Frames, Alerts, Summary, Status)"]
        AGENT["SecurityAnalystAgent<br/>(Offline Tool Router / Optional LLM)"]
        UI["Streamlit Operations Dashboard<br/>(10 Views, Maps, Charts, Chat, Scenarios 1-8)"]

        SQL --> TOOLS
        TOOLS --> AGENT
        SQL --> UI
        AGENT --> UI
    end

    VLM --> IDX
    IDX --> RULES
```

## 2. Parallel CCTV Analysis & Drone Dispatch Sequence

```mermaid
sequenceDiagram
    participant CCTV as CCTV Camera (e.g. CAM-05)
    participant IM as ParallelIncidentManager
    participant Pool as ThreadPoolExecutor
    participant Disp as DroneDispatcher
    participant Trk as DroneObjectTracker
    participant DB as SQLite Database

    CCTV->>IM: Suspicious activity detected
    IM->>DB: Create CCTVIncident record
    par Concurrent Execution
        IM->>Pool: Task A - Analyze CCTV footage & compute priority
    and
        IM->>Pool: Task B - Check drone availability, battery & distance
    end
    Pool-->>IM: Combined analysis + drone readiness
    IM->>Disp: Select highest-priority incident (Restricted > Ordinary)
    Disp->>DB: Accept DroneMission & update telemetry
    Disp->>Trk: Begin bounded area observation
    alt Visual Contact Maintained
        Trk->>DB: Save tracking points, frames, report (TRACKED_AND_RESOLVED)
    else Visual Contact Lost
        Trk->>DB: Run bounded local search sweeps
        Trk->>DB: Stop search, save last known position, notify security (HIGH alert)
    end
```
