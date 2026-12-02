"""Simulated drone area observation, anonymous object tracking, and lost-target search."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from config import DRONE_CONFIG, PROPERTY_CONFIG, get_zone_for_coordinates
from database.db import SecurityDatabase
from database.models import DroneMission, InvestigationReport, SecurityAlert, TrackingPoint
from indexing.frame_indexer import FrameIndexer
from telemetry.simulator import TelemetrySimulator
from vision.frame_generator import render_synthetic_frame
from vision.vlm_analyzer import BaseVLMAnalyzer, SimulatedVLMAnalyzer


class DroneObjectTracker:
    """Simulates bounded-property object tracking and lost-visual-contact search protocols."""

    def __init__(
        self,
        db: SecurityDatabase,
        telemetry_sim: TelemetrySimulator,
        indexer: FrameIndexer,
        vlm: Optional[BaseVLMAnalyzer] = None,
    ) -> None:
        self.db = db
        self.telemetry = telemetry_sim
        self.indexer = indexer
        self.vlm = vlm or SimulatedVLMAnalyzer()
        self._person_counter = 0
        self._vehicle_counter = 0

    def next_tracking_id(self, object_category: str) -> str:
        if object_category == "vehicle":
            self._vehicle_counter += 1
            return f"Vehicle-{self._vehicle_counter:03d}"
        self._person_counter += 1
        return f"Person-{self._person_counter:03d}"

    def _step_ts(self, base_ts: str, step_idx: int, step_seconds: int = 12) -> str:
        try:
            dt = datetime.fromisoformat(base_ts)
            return (dt + timedelta(seconds=step_idx * step_seconds)).isoformat(timespec="seconds")
        except ValueError:
            return base_ts

    def track_target(
        self,
        mission: DroneMission,
        object_category: str = "person",
        waypoints: Optional[List[Tuple[float, float]]] = None,
        lose_visual_after_step: Optional[int] = None,
        reacquire_during_search: bool = False,
        render_frames: bool = True,
        tracking_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Run simulated target tracking inside property boundaries with optional lost-target search."""
        assigned_id = tracking_id or self.next_tracking_id(object_category)
        base_x, base_y = mission.target_x, mission.target_y
        path = waypoints or [
            (base_x, base_y),
            (base_x + 18.0, base_y + 12.0),
            (base_x + 34.0, base_y + 20.0),
            (base_x + 48.0, base_y + 28.0),
        ]

        points: List[TrackingPoint] = []
        last_known_x, last_known_y = PROPERTY_CONFIG.clamp_coordinates(base_x, base_y)
        last_known_loc = mission.target_location
        step_cursor = 0

        for idx, (raw_x, raw_y) in enumerate(path):
            step_cursor += 1
            if lose_visual_after_step is not None and idx >= lose_visual_after_step:
                break

            cx, cy = PROPERTY_CONFIG.clamp_coordinates(raw_x, raw_y)
            ts = self._step_ts(mission.created_at, step_cursor)
            zone_name = get_zone_for_coordinates(cx, cy).name
            tel = self.telemetry.move_to_coordinates(
                target_x=cx,
                target_y=cy,
                timestamp=ts,
                status="TRACKING",
                location_override=zone_name,
            )

            frame_id = f"FRM-TRK-{uuid.uuid4().hex[:8].upper()}"
            frame_desc = (
                f"Drone tracking {assigned_id} ({object_category}) moving near {zone_name} "
                f"at coordinates ({cx}, {cy})."
            )
            analysis = self.vlm.analyze_frame(
                frame_text=frame_desc,
                location=zone_name,
                timestamp=ts,
                metadata={"object_category": object_category, "activity": "walking"},
            )
            img_path = None
            if render_frames:
                img_path = render_synthetic_frame(
                    frame_id=frame_id,
                    timestamp=ts,
                    location=zone_name,
                    description=analysis.description,
                    objects_detected=analysis.objects_detected,
                    object_category=object_category,
                )
            self.indexer.index_frame_and_event(
                frame_id=frame_id,
                timestamp=ts,
                location=zone_name,
                analysis=analysis,
                telemetry_id=tel.telemetry_id,
                image_path=img_path,
                tracking_id=assigned_id,
            )

            pt = TrackingPoint(
                point_id=f"TRK-{uuid.uuid4().hex[:10].upper()}",
                mission_id=mission.mission_id,
                tracking_id=assigned_id,
                object_category=object_category,
                timestamp=ts,
                x=cx,
                y=cy,
                location=zone_name,
                status="TRACKING",
                frame_id=frame_id,
                notes=f"Visual lock maintained on {assigned_id}.",
            )
            self.db.insert_tracking_point(pt)
            points.append(pt)
            last_known_x, last_known_y, last_known_loc = cx, cy, zone_name

        search_points: List[TrackingPoint] = []
        outcome = "TRACKED_AND_RESOLVED"
        security_notified = False

        if lose_visual_after_step is not None:
            # Record visual loss event and run bounded local search
            step_cursor += 1
            lost_ts = self._step_ts(mission.created_at, step_cursor)
            lost_pt = TrackingPoint(
                point_id=f"TRK-{uuid.uuid4().hex[:10].upper()}",
                mission_id=mission.mission_id,
                tracking_id=assigned_id,
                object_category=object_category,
                timestamp=lost_ts,
                x=last_known_x,
                y=last_known_y,
                location=last_known_loc,
                status="VISUAL_LOST",
                notes=f"Visual contact lost on {assigned_id}; initiating bounded local search.",
            )
            self.db.insert_tracking_point(lost_pt)
            points.append(lost_pt)

            r = DRONE_CONFIG.search_radius_m
            offsets = [(r * 0.6, 0.0), (-r * 0.6, r * 0.5), (0.0, -r * 0.7)]
            reacquired = False
            for s_idx in range(min(DRONE_CONFIG.max_lost_target_search_steps, len(offsets))):
                step_cursor += 1
                dx, dy = offsets[s_idx]
                sx, sy = PROPERTY_CONFIG.clamp_coordinates(last_known_x + dx, last_known_y + dy)
                s_ts = self._step_ts(mission.created_at, step_cursor)
                s_loc = get_zone_for_coordinates(sx, sy).name
                self.telemetry.move_to_coordinates(
                    target_x=sx,
                    target_y=sy,
                    timestamp=s_ts,
                    status="SEARCHING_LAST_KNOWN",
                    location_override=s_loc,
                )

                if reacquire_during_search and s_idx == 1:
                    reacquired = True
                    rec_pt = TrackingPoint(
                        point_id=f"TRK-{uuid.uuid4().hex[:10].upper()}",
                        mission_id=mission.mission_id,
                        tracking_id=assigned_id,
                        object_category=object_category,
                        timestamp=s_ts,
                        x=sx,
                        y=sy,
                        location=s_loc,
                        status="TRACKING_RESUMED",
                        notes=f"Target {assigned_id} reacquired during bounded search.",
                    )
                    self.db.insert_tracking_point(rec_pt)
                    points.append(rec_pt)
                    search_points.append(rec_pt)
                    last_known_x, last_known_y, last_known_loc = sx, sy, s_loc
                    outcome = "TARGET_REACQUIRED_AND_TRACKED"
                    break

                sp = TrackingPoint(
                    point_id=f"TRK-{uuid.uuid4().hex[:10].upper()}",
                    mission_id=mission.mission_id,
                    tracking_id=assigned_id,
                    object_category=object_category,
                    timestamp=s_ts,
                    x=sx,
                    y=sy,
                    location=s_loc,
                    status="SEARCHING",
                    notes=f"Search sweep {s_idx + 1}/{DRONE_CONFIG.max_lost_target_search_steps} around last known position.",
                )
                self.db.insert_tracking_point(sp)
                points.append(sp)
                search_points.append(sp)

            if not reacquired:
                step_cursor += 1
                term_ts = self._step_ts(mission.created_at, step_cursor)
                outcome = "TARGET_LOST_SEARCH_TERMINATED"
                security_notified = True
                term_pt = TrackingPoint(
                    point_id=f"TRK-{uuid.uuid4().hex[:10].upper()}",
                    mission_id=mission.mission_id,
                    tracking_id=assigned_id,
                    object_category=object_category,
                    timestamp=term_ts,
                    x=last_known_x,
                    y=last_known_y,
                    location=last_known_loc,
                    status="SEARCH_TERMINATED",
                    notes=(
                        f"Search stopped after {len(search_points)} sweeps inside property boundary. "
                        f"Last known position ({last_known_x}, {last_known_y}) saved and security notified."
                    ),
                )
                self.db.insert_tracking_point(term_pt)
                points.append(term_pt)

                self.db.insert_alert(
                    SecurityAlert(
                        alert_id=f"ALT-{uuid.uuid4().hex[:10].upper()}",
                        rule_name="LostTargetSecurityNotification",
                        severity="HIGH",
                        timestamp=term_ts,
                        location=last_known_loc,
                        event_id=mission.incident_id,
                        event_details=(
                            f"Drone lost visual contact with {assigned_id} after local search. "
                            f"Last known position: ({last_known_x}, {last_known_y}) in {last_known_loc}."
                        ),
                        recommended_action="Deploy on-ground security patrol to last known coordinates.",
                    )
                )

        # Complete mission & save investigation report
        completed_ts = self._step_ts(mission.created_at, step_cursor + 1)
        mission.status = "COMPLETED" if outcome != "TARGET_LOST_SEARCH_TERMINATED" else "SEARCH_TERMINATED"
        mission.completed_at = completed_ts
        summary = (
            f"Investigation {mission.mission_id} for {assigned_id} finished with outcome={outcome}. "
            f"Recorded {len(points)} tracking points; last known position=({last_known_x}, {last_known_y}) "
            f"at {last_known_loc}. Security notified={security_notified}."
        )
        mission.summary = summary
        self.db.insert_mission(mission)

        report = InvestigationReport(
            report_id=f"RPT-{uuid.uuid4().hex[:10].upper()}",
            mission_id=mission.mission_id,
            incident_id=mission.incident_id,
            tracking_id=assigned_id,
            created_at=completed_ts,
            outcome=outcome,
            last_known_x=last_known_x,
            last_known_y=last_known_y,
            last_known_location=last_known_loc,
            security_notified=security_notified,
            summary=summary,
            details={
                "total_points": len(points),
                "search_sweeps": len(search_points),
                "property_boundary_enforced": True,
                "target_location": mission.target_location,
            },
        )
        self.db.insert_investigation_report(report)
        self.telemetry.status = "PATROL"
        self.telemetry.emit(timestamp=completed_ts)

        return {
            "tracking_id": assigned_id,
            "mission": mission,
            "points": points,
            "search_points": search_points,
            "report": report,
        }
