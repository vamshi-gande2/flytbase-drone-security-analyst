"""Unified simulation orchestrator connecting telemetry, vision, indexing, alerts, CCTV, drone, and agent."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent.security_agent import SecurityAnalystAgent
from alerts.alert_engine import AlertEngine
from cctv.camera_network import CCTVNetwork
from cctv.incident_manager import ParallelIncidentManager
from database.db import SecurityDatabase
from database.models import FrameRecord, SecurityEvent
from drone.dispatcher import DroneDispatcher
from drone.tracker import DroneObjectTracker
from indexing.frame_indexer import FrameIndexer
from telemetry.simulator import TelemetrySimulator
from vision.frame_generator import render_synthetic_frame
from vision.vlm_analyzer import BaseVLMAnalyzer, get_vlm_analyzer


class SecurityOrchestrator:
    """High-level coordinator for running live simulations, scenarios 1-8, and scale benchmarks."""

    def __init__(
        self,
        db_path: Optional[Path | str] = None,
        use_real_vlm: bool = False,
        allow_vlm_download: bool = False,
        render_images: bool = True,
    ) -> None:
        self.db = SecurityDatabase(db_path=db_path)
        self.telemetry = TelemetrySimulator(db=self.db)
        self.vlm: BaseVLMAnalyzer = get_vlm_analyzer(
            use_real_vlm=use_real_vlm, allow_download=allow_vlm_download
        )
        self.indexer = FrameIndexer(db=self.db)
        self.alert_engine = AlertEngine(db=self.db)
        self.cctv = CCTVNetwork()
        self.incident_manager = ParallelIncidentManager(
            db=self.db, cctv_network=self.cctv, telemetry_sim=self.telemetry
        )
        self.dispatcher = DroneDispatcher(
            db=self.db, telemetry_sim=self.telemetry, cctv_network=self.cctv
        )
        self.tracker = DroneObjectTracker(
            db=self.db, telemetry_sim=self.telemetry, indexer=self.indexer, vlm=self.vlm
        )
        self.agent = SecurityAnalystAgent(db=self.db)
        self.render_images = render_images

    def set_vlm_mode(self, use_real_vlm: bool, allow_download: bool = False) -> None:
        self.vlm = get_vlm_analyzer(use_real_vlm=use_real_vlm, allow_download=allow_vlm_download)
        self.tracker.vlm = self.vlm

    def reset_workspace(self) -> None:
        self.db.clear_all()
        self.telemetry.reset_to_dock()
        self.cctv = CCTVNetwork()
        self.incident_manager.cctv = self.cctv
        self.dispatcher.cctv = self.cctv
        self.agent.reset_context()

    def process_drone_frame(
        self,
        frame_text: str,
        location: str,
        timestamp: str,
        frame_id: Optional[str] = None,
        tracking_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Simulate drone telemetry + video frame VLM analysis + indexing + alert evaluation."""
        fid = frame_id or f"FRM-{uuid.uuid4().hex[:8].upper()}"
        tel = self.telemetry.move_to_zone(zone_name=location, timestamp=timestamp, status="PATROL")

        prelim = self.vlm.analyze_frame(
            frame_text=frame_text,
            location=location,
            timestamp=timestamp,
            metadata=metadata,
        )
        image_path = None
        if self.render_images:
            image_path = render_synthetic_frame(
                frame_id=fid,
                timestamp=timestamp,
                location=location,
                description=prelim.description,
                objects_detected=prelim.objects_detected,
                object_category=prelim.object_category,
                object_attributes=prelim.object_attributes,
            )

        # If real BLIP VLM is enabled, pass the rendered frame path into analyze_frame
        analysis = (
            self.vlm.analyze_frame(
                frame_text=frame_text,
                location=location,
                timestamp=timestamp,
                image_path=image_path,
                metadata=metadata,
            )
            if self.vlm.is_real_model and image_path
            else prelim
        )

        event = self.indexer.index_frame_and_event(
            frame_id=fid,
            timestamp=timestamp,
            location=location,
            analysis=analysis,
            telemetry_id=tel.telemetry_id,
            image_path=image_path,
            tracking_id=tracking_id,
        )
        alerts = self.alert_engine.evaluate_event(event, persist=True)
        return {
            "telemetry": tel,
            "analysis": analysis,
            "event": event,
            "alerts": alerts,
            "image_path": image_path,
        }

    def run_scenario(self, scenario_id: int, base_date: Optional[str] = None) -> Dict[str, Any]:
        """Execute a specific scenario (1..8) and return structured results."""
        day = base_date or datetime.now().strftime("%Y-%m-%d")

        if scenario_id == 1:
            return self.process_drone_frame(
                frame_text="Blue Ford F150 pickup truck entering the main gate",
                location="Main Gate",
                timestamp=f"{day}T10:00:00",
                frame_id="FRM-SCEN1-1000",
                tracking_id="Vehicle-001",
            )

        if scenario_id == 2:
            # Ensure scenario 1 sighting exists if run standalone
            if not self.db.query_events(object_query="Blue Ford F150", limit=5):
                self.run_scenario(1, base_date=day)
            return self.process_drone_frame(
                frame_text="Blue Ford F150 pickup truck spotted entering near main gate again",
                location="Main Gate",
                timestamp=f"{day}T14:00:00",
                frame_id="FRM-SCEN2-1400",
                tracking_id="Vehicle-001",
            )

        if scenario_id == 3:
            return self.process_drone_frame(
                frame_text="Person walking near the warehouse exterior corridor",
                location="Warehouse",
                timestamp=f"{day}T15:30:00",
                frame_id="FRM-SCEN3-1530",
            )

        if scenario_id == 4:
            return self.process_drone_frame(
                frame_text="Person entering Restricted Warehouse Zone at midnight without badge",
                location="Restricted Warehouse Zone",
                timestamp=f"{day}T00:01:00",
                frame_id="FRM-SCEN4-0001",
                metadata={"activity": "restricted_entry", "object_category": "person"},
            )

        if scenario_id == 5:
            res_cam1 = self.incident_manager.handle_detection(
                camera_id="CAM-01",
                detection_type="suspicious_activity",
                description="Unidentified person lingering near main gate outer bollard",
                timestamp=f"{day}T21:15:00",
            )
            res_cam5 = self.incident_manager.handle_detection(
                camera_id="CAM-05",
                detection_type="restricted_entry",
                description="Unauthorized person detected entering Restricted Warehouse Zone",
                timestamp=f"{day}T21:15:02",
            )
            dispatch_res = self.dispatcher.dispatch_highest_priority(
                [res_cam1["incident"], res_cam5["incident"]]
            )
            return {
                "cam1_result": res_cam1,
                "cam5_result": res_cam5,
                "dispatch_decision": dispatch_res,
            }

        if scenario_id == 6:
            return self.incident_manager.handle_detection(
                camera_id="CAM-02",
                detection_type="after_hours_motion",
                description="Motion detected near Loading Bay roll-up door",
                timestamp=f"{day}T22:45:00",
            )

        if scenario_id == 7:
            inc_res = self.incident_manager.handle_detection(
                camera_id="CAM-04",
                detection_type="perimeter_person",
                description="Person spotted along North Perimeter service road",
                timestamp=f"{day}T23:10:00",
            )
            mission = self.dispatcher.dispatch_for_incident(inc_res["incident"])
            track_res = self.tracker.track_target(
                mission=mission,
                object_category="person",
                waypoints=[
                    (455.0, 875.0),
                    (475.0, 860.0),
                    (495.0, 845.0),
                    (515.0, 830.0),
                ],
                lose_visual_after_step=None,
                render_frames=self.render_images,
            )
            return {"incident_res": inc_res, "tracking_res": track_res}

        if scenario_id == 8:
            inc_res = self.incident_manager.handle_detection(
                camera_id="CAM-05",
                detection_type="restricted_entry",
                description="Intruder leaving Restricted Warehouse Zone toward east corridor",
                timestamp=f"{day}T23:40:00",
            )
            mission = self.dispatcher.dispatch_for_incident(inc_res["incident"])
            track_res = self.tracker.track_target(
                mission=mission,
                object_category="person",
                waypoints=[
                    (825.0, 755.0),
                    (850.0, 740.0),
                    (875.0, 725.0),
                    (905.0, 710.0),
                ],
                lose_visual_after_step=2,
                reacquire_during_search=False,
                render_frames=self.render_images,
            )
            return {"incident_res": inc_res, "tracking_res": track_res}

        raise ValueError(f"Invalid scenario ID: {scenario_id}. Expected 1..8.")

    def run_all_scenarios(self, reset_first: bool = True, base_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """Run Scenarios 1 through 8 sequentially and return a summary list."""
        if reset_first:
            self.reset_workspace()
        results: List[Dict[str, Any]] = []
        for sid in range(1, 9):
            res = self.run_scenario(sid, base_date=base_date)
            results.append({"scenario_id": sid, "result": res})
        return results

    def run_scale_benchmark(self, num_frames: int = 5000) -> Dict[str, Any]:
        """Demonstrate large-scale SQLite frame indexing & query performance."""
        start_dt = datetime(2026, 12, 2, 0, 0, 0)
        zones = ["Main Gate", "Parking Lot", "Loading Bay", "Warehouse", "North Perimeter"]
        frames: List[FrameRecord] = []
        events: List[SecurityEvent] = []

        for i in range(num_frames):
            ts = (start_dt + timedelta(seconds=i * 15)).isoformat(timespec="seconds")
            loc = zones[i % len(zones)]
            fid = f"FRM-BENCH-{i:05d}"
            if i % 25 == 0:
                desc = f"Blue Ford F150 truck observed passing {loc}"
                objs = ["blue Ford F150", "truck", "vehicle"]
                cat = "vehicle"
                attrs = {"color": "blue", "make_model": "Ford F150"}
                act = "entering"
            elif i % 7 == 0:
                desc = f"Person walking along {loc}"
                objs = ["person"]
                cat = "person"
                attrs = {"attire": "workwear"}
                act = "walking"
            else:
                desc = f"Routine aerial patrol sweep over {loc} with clear perimeter"
                objs = []
                cat = "none"
                attrs = {}
                act = "patrol_observation"

            frames.append(
                FrameRecord(
                    frame_id=fid,
                    timestamp=ts,
                    location=loc,
                    description=desc,
                    objects_detected=objs,
                    source="simulated_vlm",
                    is_real_model=False,
                )
            )
            events.append(
                SecurityEvent(
                    event_id=f"EVT-BENCH-{i:05d}",
                    frame_id=fid,
                    timestamp=ts,
                    object_category=cat,
                    object_attributes=attrs,
                    location=loc,
                    activity=act,
                    description=desc,
                    source="simulated_vlm",
                    confidence=0.95,
                )
            )

        t0 = time.perf_counter()
        inserted_frames = self.db.insert_frames_batch(frames)
        inserted_events = self.db.insert_events_batch(events)
        insert_ms = round((time.perf_counter() - t0) * 1000, 2)

        t1 = time.perf_counter()
        truck_frames = self.indexer.search_frames(object_query="blue truck", limit=500)
        fts_query_ms = round((time.perf_counter() - t1) * 1000, 2)

        t2 = time.perf_counter()
        time_events = self.indexer.search_events(
            location="Main Gate",
            start_time="2026-12-02T08:00:00",
            end_time="2026-12-02T14:00:00",
            limit=500,
        )
        range_query_ms = round((time.perf_counter() - t2) * 1000, 2)

        return {
            "frames_indexed": inserted_frames,
            "events_logged": inserted_events,
            "batch_insert_ms": insert_ms,
            "blue_truck_matches": len(truck_frames),
            "blue_truck_query_ms": fts_query_ms,
            "time_location_matches": len(time_events),
            "time_location_query_ms": range_query_ms,
        }
