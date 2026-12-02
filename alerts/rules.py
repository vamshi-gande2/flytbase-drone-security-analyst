"""Configurable security alert rules for drone and CCTV event streams."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import List, Optional

from config import ALERT_RULES_CONFIG, PROPERTY_ZONES, AlertRuleConfig
from database.db import SecurityDatabase
from database.models import SecurityAlert, SecurityEvent


def _parse_hour(ts: str) -> int:
    try:
        return datetime.fromisoformat(ts).hour
    except ValueError:
        return 12


def _is_nighttime(ts: str, cfg: AlertRuleConfig) -> bool:
    hour = _parse_hour(ts)
    if cfg.night_start_hour > cfg.night_end_hour:
        return hour >= cfg.night_start_hour or hour < cfg.night_end_hour
    return cfg.night_start_hour <= hour < cfg.night_end_hour


class BaseSecurityRule(ABC):
    """Base class for configurable security alert rules."""

    rule_name: str = "BaseRule"

    @abstractmethod
    def evaluate(
        self, event: SecurityEvent, db: SecurityDatabase, cfg: AlertRuleConfig
    ) -> Optional[SecurityAlert]:
        """Evaluate an event and optionally return a triggered SecurityAlert."""


class RestrictedAreaRule(BaseSecurityRule):
    """Triggers CRITICAL alerts when entry or activity occurs inside a restricted zone."""

    rule_name = "RestrictedAreaRule"

    def evaluate(
        self, event: SecurityEvent, db: SecurityDatabase, cfg: AlertRuleConfig
    ) -> Optional[SecurityAlert]:
        zone = PROPERTY_ZONES.get(event.location)
        is_restricted = (zone is not None and zone.is_restricted) or (
            "restricted" in event.location.lower()
        )
        if not (is_restricted or event.activity == "restricted_entry"):
            return None
        if event.object_category == "none" and event.activity == "patrol_observation":
            return None

        return SecurityAlert(
            alert_id=f"ALT-{uuid.uuid4().hex[:10].upper()}",
            rule_name=self.rule_name,
            severity="CRITICAL",
            timestamp=event.timestamp,
            location=event.location,
            event_id=event.event_id,
            event_details=(
                f"Restricted-area entry detected at {event.location}: {event.description}"
            ),
            recommended_action=(
                "Dispatch security drone immediately for visual tracking and alert on-site security."
            ),
        )


class LoiteringRule(BaseSecurityRule):
    """Triggers HIGH/MEDIUM alerts for person loitering or repeated dwell at one zone."""

    rule_name = "LoiteringRule"

    def evaluate(
        self, event: SecurityEvent, db: SecurityDatabase, cfg: AlertRuleConfig
    ) -> Optional[SecurityAlert]:
        if event.object_category != "person":
            return None

        if event.activity == "loitering":
            severity = "HIGH" if _is_nighttime(event.timestamp, cfg) else "MEDIUM"
            return SecurityAlert(
                alert_id=f"ALT-{uuid.uuid4().hex[:10].upper()}",
                rule_name=self.rule_name,
                severity=severity,
                timestamp=event.timestamp,
                location=event.location,
                event_id=event.event_id,
                event_details=f"Person loitering at {event.location}: {event.description}",
                recommended_action="Continue drone observation and verify identity via security guard.",
            )

        # Check dwell frequency in the same location within 30 minutes
        try:
            event_dt = datetime.fromisoformat(event.timestamp)
            window_start = (event_dt - timedelta(minutes=30)).isoformat(timespec="seconds")
        except ValueError:
            return None

        recent = db.query_events(
            object_query="person",
            location=event.location,
            start_time=window_start,
            end_time=event.timestamp,
            limit=20,
        )
        if len(recent) >= cfg.loitering_dwell_threshold:
            return SecurityAlert(
                alert_id=f"ALT-{uuid.uuid4().hex[:10].upper()}",
                rule_name=self.rule_name,
                severity="MEDIUM",
                timestamp=event.timestamp,
                location=event.location,
                event_id=event.event_id,
                event_details=(
                    f"Repeated person presence ({len(recent)} sightings in 30m) at {event.location}."
                ),
                recommended_action="Monitor person movement trajectory and inspect zone perimeter.",
            )
        return None


class NighttimeSuspiciousActivityRule(BaseSecurityRule):
    """Triggers HIGH alerts for human/vehicle activity during configured nighttime hours."""

    rule_name = "NighttimeSuspiciousActivityRule"

    def evaluate(
        self, event: SecurityEvent, db: SecurityDatabase, cfg: AlertRuleConfig
    ) -> Optional[SecurityAlert]:
        if not _is_nighttime(event.timestamp, cfg):
            return None
        if event.object_category == "none":
            return None
        if event.activity == "patrol_observation" and event.source == "simulated_vlm":
            return None

        return SecurityAlert(
            alert_id=f"ALT-{uuid.uuid4().hex[:10].upper()}",
            rule_name=self.rule_name,
            severity="HIGH",
            timestamp=event.timestamp,
            location=event.location,
            event_id=event.event_id,
            event_details=(
                f"Nighttime suspicious activity ({event.object_category}, {event.activity}) "
                f"at {event.location}: {event.description}"
            ),
            recommended_action="Enable spotlight/thermal drone inspection and notify night-shift guard.",
        )


class RepeatedVehicleRule(BaseSecurityRule):
    """Triggers alerts when the same vehicle signature appears multiple times in a time window."""

    rule_name = "RepeatedVehicleRule"

    def evaluate(
        self, event: SecurityEvent, db: SecurityDatabase, cfg: AlertRuleConfig
    ) -> Optional[SecurityAlert]:
        if event.object_category != "vehicle":
            return None

        color = str(event.object_attributes.get("color", "")).strip()
        make_model = str(event.object_attributes.get("make_model", "")).strip()
        signature = f"{color} {make_model}".strip()
        if not signature:
            return None

        try:
            event_dt = datetime.fromisoformat(event.timestamp)
            window_start = (
                event_dt - timedelta(hours=cfg.repeated_vehicle_window_hours)
            ).isoformat(timespec="seconds")
        except ValueError:
            window_start = None

        matches = db.query_events(
            object_query=signature,
            start_time=window_start,
            end_time=event.timestamp,
            limit=50,
        )
        # Ensure current event is counted cleanly without double-counting if already saved
        match_ids = {m["event_id"] for m in matches}
        match_ids.add(event.event_id)
        count = len(match_ids)

        if count >= cfg.repeated_vehicle_threshold:
            severity = "HIGH" if _is_nighttime(event.timestamp, cfg) else "MEDIUM"
            return SecurityAlert(
                alert_id=f"ALT-{uuid.uuid4().hex[:10].upper()}",
                rule_name=self.rule_name,
                severity=severity,
                timestamp=event.timestamp,
                location=event.location,
                event_id=event.event_id,
                event_details=(
                    f"Repeated vehicle sighting: '{signature}' observed {count} times "
                    f"within {cfg.repeated_vehicle_window_hours}h (latest at {event.location})."
                ),
                recommended_action="Verify vehicle authorization log and cross-check license plate.",
            )
        return None


class PerimeterIntrusionRule(BaseSecurityRule):
    """Triggers HIGH alerts on intrusion activities or perimeter fence anomalies."""

    rule_name = "PerimeterIntrusionRule"

    def evaluate(
        self, event: SecurityEvent, db: SecurityDatabase, cfg: AlertRuleConfig
    ) -> Optional[SecurityAlert]:
        is_perimeter = "perimeter" in event.location.lower() or "fence" in event.location.lower()
        if event.activity == "intrusion" or (is_perimeter and event.object_category == "person"):
            return SecurityAlert(
                alert_id=f"ALT-{uuid.uuid4().hex[:10].upper()}",
                rule_name=self.rule_name,
                severity="HIGH",
                timestamp=event.timestamp,
                location=event.location,
                event_id=event.event_id,
                event_details=f"Perimeter anomaly at {event.location}: {event.description}",
                recommended_action="Dispatch drone to perimeter sector for boundary verification.",
            )
        return None
