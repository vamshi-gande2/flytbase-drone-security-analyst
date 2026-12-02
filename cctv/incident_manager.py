"""Parallel CCTV footage analysis and drone dispatch preparation coordinator."""

from __future__ import annotations

import math
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from cctv.camera_network import CCTVCamera, CCTVNetwork
from config import DRONE_CONFIG
from database.db import SecurityDatabase
from database.models import CCTVIncident, SecurityAlert, SecurityEvent
from telemetry.simulator import TelemetrySimulator


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class ParallelIncidentManager:
    """Runs CCTV footage analysis and drone dispatch readiness concurrently when an incident occurs."""

    def __init__(
        self,
        db: SecurityDatabase,
        cctv_network: CCTVNetwork,
        telemetry_sim: TelemetrySimulator,
        simulated_task_delay_s: float = 0.05,
    ) -> None:
        self.db = db
        self.cctv = cctv_network
        self.telemetry = telemetry_sim
        self.simulated_task_delay_s = simulated_task_delay_s

    def _compute_priority(
        self, cam: CCTVCamera, detection_type: str, timestamp: str
    ) -> Tuple[int, str]:
        score = 40
        if cam.is_restricted_zone or "restricted" in detection_type.lower():
            score += 55
        if "intrusion" in detection_type.lower() or "breach" in detection_type.lower():
            score += 20
        try:
            hour = datetime.fromisoformat(timestamp).hour
            if hour >= 22 or hour < 5:
                score += 15
        except ValueError:
            pass
        score = min(100, score)
        if score >= 85:
            severity = "CRITICAL"
        elif score >= 65:
            severity = "HIGH"
        elif score >= 45:
            severity = "MEDIUM"
        else:
            severity = "LOW"
        return score, severity

    def _analyze_cctv_footage(
        self, cam: CCTVCamera, detection_type: str, description: str, timestamp: str
    ) -> Dict[str, Any]:
        started = _now_iso()
        t0 = time.perf_counter()
        if self.simulated_task_delay_s > 0:
            time.sleep(self.simulated_task_delay_s)
        priority_score, severity = self._compute_priority(cam, detection_type, timestamp)
        summary = (
            f"CCTV analysis on {cam.name} ({cam.monitored_zone}): detected '{detection_type}' — "
            f"{description}. Zone restricted={cam.is_restricted_zone}, severity={severity}, "
            f"priority_score={priority_score}."
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        finished = _now_iso()
        return {
            "started_at": started,
            "finished_at": finished,
            "elapsed_ms": elapsed_ms,
            "priority_score": priority_score,
            "severity": severity,
            "summary": summary,
        }

    def _prepare_drone_readiness(self, cam: CCTVCamera) -> Dict[str, Any]:
        started = _now_iso()
        t0 = time.perf_counter()
        if self.simulated_task_delay_s > 0:
            time.sleep(self.simulated_task_delay_s)
        distance_m = round(math.hypot(cam.x - self.telemetry.x, cam.y - self.telemetry.y), 2)
        battery_ok = self.telemetry.battery_pct >= DRONE_CONFIG.min_dispatch_battery_pct
        available = self.telemetry.status in ("DOCKED", "PATROL", "RETURNING", "ON_SCENE")
        eta_seconds = round(distance_m / max(1.0, DRONE_CONFIG.cruise_speed_mps), 1)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        finished = _now_iso()
        return {
            "started_at": started,
            "finished_at": finished,
            "elapsed_ms": elapsed_ms,
            "drone_id": self.telemetry.drone_id,
            "drone_status": self.telemetry.status,
            "battery_pct": self.telemetry.battery_pct,
            "battery_ok": battery_ok,
            "available": available,
            "distance_m": distance_m,
            "eta_seconds": eta_seconds,
        }

    def handle_detection(
        self,
        camera_id: str,
        detection_type: str,
        description: str,
        timestamp: str,
        object_category: str = "person",
    ) -> Dict[str, Any]:
        """Create incident immediately and run CCTV analysis + drone prep in parallel."""
        cam = self.cctv.get_camera(camera_id)
        self.cctv.record_detection(
            camera_id=camera_id,
            detection_type=detection_type,
            description=description,
            timestamp=timestamp,
            object_category=object_category,
        )
        incident_id = f"INC-{uuid.uuid4().hex[:10].upper()}"

        # Run CCTV analysis and drone dispatch preparation concurrently
        wall_t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=2) as pool:
            cctv_future = pool.submit(
                self._analyze_cctv_footage, cam, detection_type, description, timestamp
            )
            drone_future = pool.submit(self._prepare_drone_readiness, cam)
            cctv_res = cctv_future.result()
            drone_res = drone_future.result()
        total_wall_ms = round((time.perf_counter() - wall_t0) * 1000, 2)

        if not drone_res["battery_ok"]:
            decision = "HOLD_LOW_BATTERY"
        elif cctv_res["priority_score"] >= 85:
            decision = "DISPATCH_IMMEDIATE_HIGH_PRIORITY"
        elif drone_res["available"]:
            decision = "DISPATCH_READY"
        else:
            decision = "QUEUE_FOR_DISPATCH"

        incident = CCTVIncident(
            incident_id=incident_id,
            camera_id=cam.camera_id,
            camera_name=cam.name,
            location=cam.location,
            monitored_zone=cam.monitored_zone,
            timestamp=timestamp,
            detection_type=detection_type,
            description=description,
            is_restricted_zone=cam.is_restricted_zone,
            priority_score=cctv_res["priority_score"],
            severity=cctv_res["severity"],
            status="ANALYZED",
            cctv_analysis_summary=cctv_res["summary"],
            cctv_analysis_started_at=cctv_res["started_at"],
            cctv_analysis_finished_at=cctv_res["finished_at"],
            drone_prep_started_at=drone_res["started_at"],
            drone_prep_finished_at=drone_res["finished_at"],
            dispatch_decision=decision,
        )
        self.db.insert_cctv_incident(incident)

        # Log CCTV detection as an event + alert when restricted/suspicious
        ev_id = f"EVT-{uuid.uuid4().hex[:10].upper()}"
        self.db.insert_event(
            SecurityEvent(
                event_id=ev_id,
                frame_id=f"CCTV-{cam.camera_id}-{uuid.uuid4().hex[:6].upper()}",
                timestamp=timestamp,
                object_category=object_category,
                object_attributes={"camera_id": cam.camera_id, "detection_type": detection_type},
                location=cam.location,
                activity="restricted_entry" if cam.is_restricted_zone else detection_type,
                description=f"[{cam.name}] {description}",
                source="cctv_camera",
                confidence=0.92,
                tracking_id=None,
            )
        )
        if cam.is_restricted_zone or cctv_res["severity"] in ("CRITICAL", "HIGH"):
            self.db.insert_alert(
                SecurityAlert(
                    alert_id=f"ALT-{uuid.uuid4().hex[:10].upper()}",
                    rule_name="CCTVPriorityIncidentRule",
                    severity=cctv_res["severity"],
                    timestamp=timestamp,
                    location=cam.location,
                    event_id=ev_id,
                    event_details=f"{cam.name}: {description}",
                    recommended_action=f"Dispatch decision: {decision} (ETA {drone_res['eta_seconds']}s).",
                )
            )

        return {
            "incident": incident,
            "cctv_analysis": cctv_res,
            "drone_readiness": drone_res,
            "parallel_wall_ms": total_wall_ms,
        }

    def prioritize_incidents(self, incidents: List[CCTVIncident]) -> List[CCTVIncident]:
        """Rank competing CCTV incidents so restricted-area incidents always preempt ordinary ones."""
        return sorted(
            incidents,
            key=lambda inc: (1 if inc.is_restricted_zone else 0, inc.priority_score),
            reverse=True,
        )
