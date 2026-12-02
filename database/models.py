"""Typed domain models for telemetry, frames, events, alerts, CCTV, and drone tracking."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class TelemetryRecord:
    telemetry_id: str
    drone_id: str
    timestamp: str
    x: float
    y: float
    latitude: float
    longitude: float
    altitude_m: float
    speed_mps: float
    battery_pct: float
    heading_deg: float
    location: str
    status: str = "PATROL"


@dataclass
class FrameRecord:
    frame_id: str
    timestamp: str
    location: str
    description: str
    objects_detected: List[str] = field(default_factory=list)
    source: str = "simulated_vlm"
    telemetry_id: Optional[str] = None
    image_path: Optional[str] = None
    is_real_model: bool = False


@dataclass
class SecurityEvent:
    event_id: str
    frame_id: str
    timestamp: str
    object_category: str
    object_attributes: Dict[str, Any]
    location: str
    activity: str
    description: str
    source: str
    confidence: Optional[float] = None
    tracking_id: Optional[str] = None


@dataclass
class SecurityAlert:
    alert_id: str
    rule_name: str
    severity: str
    timestamp: str
    location: str
    event_id: str
    event_details: str
    recommended_action: str
    acknowledged: bool = False


@dataclass
class CCTVIncident:
    incident_id: str
    camera_id: str
    camera_name: str
    location: str
    monitored_zone: str
    timestamp: str
    detection_type: str
    description: str
    is_restricted_zone: bool
    priority_score: int
    severity: str
    status: str = "OPEN"
    cctv_analysis_summary: str = ""
    cctv_analysis_started_at: Optional[str] = None
    cctv_analysis_finished_at: Optional[str] = None
    drone_prep_started_at: Optional[str] = None
    drone_prep_finished_at: Optional[str] = None
    dispatch_decision: str = ""
    mission_id: Optional[str] = None


@dataclass
class DroneMission:
    mission_id: str
    incident_id: str
    drone_id: str
    target_location: str
    target_x: float
    target_y: float
    distance_m: float
    priority_score: int
    status: str
    created_at: str
    accepted_at: Optional[str] = None
    arrived_at: Optional[str] = None
    completed_at: Optional[str] = None
    summary: str = ""


@dataclass
class TrackingPoint:
    point_id: str
    mission_id: str
    tracking_id: str
    object_category: str
    timestamp: str
    x: float
    y: float
    location: str
    status: str
    frame_id: Optional[str] = None
    notes: str = ""


@dataclass
class InvestigationReport:
    report_id: str
    mission_id: str
    incident_id: str
    tracking_id: str
    created_at: str
    outcome: str
    last_known_x: float
    last_known_y: float
    last_known_location: str
    security_notified: bool
    summary: str
    details: Dict[str, Any] = field(default_factory=dict)
