"""Intelligent drone dispatch planner that selects and executes priority investigations."""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from cctv.camera_network import CCTVNetwork
from config import DRONE_CONFIG
from database.db import SecurityDatabase
from database.models import CCTVIncident, DroneMission
from telemetry.simulator import TelemetrySimulator


class DroneDispatcher:
    """Evaluates prioritized CCTV incidents against drone readiness and dispatches simulated missions."""

    def __init__(
        self,
        db: SecurityDatabase,
        telemetry_sim: TelemetrySimulator,
        cctv_network: CCTVNetwork,
    ) -> None:
        self.db = db
        self.telemetry = telemetry_sim
        self.cctv = cctv_network

    def dispatch_for_incident(
        self, incident: CCTVIncident, timestamp: Optional[str] = None
    ) -> DroneMission:
        """Accept an investigation mission for the incident and fly simulated drone to target zone."""
        cam = self.cctv.get_camera(incident.camera_id)
        distance_m = round(math.hypot(cam.x - self.telemetry.x, cam.y - self.telemetry.y), 2)
        now_ts = timestamp or incident.timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds")

        if self.telemetry.battery_pct < DRONE_CONFIG.min_dispatch_battery_pct:
            mission = DroneMission(
                mission_id=f"MSN-{uuid.uuid4().hex[:10].upper()}",
                incident_id=incident.incident_id,
                drone_id=self.telemetry.drone_id,
                target_location=cam.location,
                target_x=cam.x,
                target_y=cam.y,
                distance_m=distance_m,
                priority_score=incident.priority_score,
                status="ABORTED_LOW_BATTERY",
                created_at=now_ts,
                summary=f"Mission aborted: battery {self.telemetry.battery_pct}% below threshold.",
            )
            self.db.insert_mission(mission)
            return mission

        mission_id = f"MSN-{uuid.uuid4().hex[:10].upper()}"
        # Simulate mission acceptance -> transit -> arrival on scene
        self.telemetry.move_to_coordinates(
            target_x=cam.x,
            target_y=cam.y,
            timestamp=now_ts,
            altitude_m=DRONE_CONFIG.patrol_altitude_m,
            speed_mps=DRONE_CONFIG.cruise_speed_mps,
            status="ON_SCENE",
            location_override=cam.location,
        )

        mission = DroneMission(
            mission_id=mission_id,
            incident_id=incident.incident_id,
            drone_id=self.telemetry.drone_id,
            target_location=cam.location,
            target_x=cam.x,
            target_y=cam.y,
            distance_m=distance_m,
            priority_score=incident.priority_score,
            status="ON_SCENE",
            created_at=now_ts,
            accepted_at=now_ts,
            arrived_at=now_ts,
            summary=(
                f"Drone {self.telemetry.drone_id} accepted priority-{incident.priority_score} mission "
                f"from {incident.camera_name} and arrived at {cam.location} ({distance_m}m)."
            ),
        )
        self.db.insert_mission(mission)

        incident.status = "DRONE_DISPATCHED"
        incident.mission_id = mission_id
        self.db.insert_cctv_incident(incident)
        return mission

    def dispatch_highest_priority(self, incidents: List[CCTVIncident]) -> Dict[str, Any]:
        """Select the highest-priority incident (restricted zones first) and dispatch the drone."""
        if not incidents:
            raise ValueError("No incidents provided for dispatch.")
        ranked = sorted(
            incidents,
            key=lambda inc: (1 if inc.is_restricted_zone else 0, inc.priority_score),
            reverse=True,
        )
        selected = ranked[0]
        deferred = ranked[1:]
        for inc in deferred:
            inc.status = "QUEUED_LOWER_PRIORITY"
            self.db.insert_cctv_incident(inc)
        mission = self.dispatch_for_incident(selected)
        return {"selected_incident": selected, "deferred_incidents": deferred, "mission": mission}
