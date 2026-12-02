"""Simulated drone telemetry generator anchored to monitored property zones."""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timedelta
from typing import List, Optional

from config import DRONE_CONFIG, PROPERTY_CONFIG, PROPERTY_ZONES, get_zone_for_coordinates
from database.db import SecurityDatabase
from database.models import TelemetryRecord


class TelemetrySimulator:
    """Simulates realistic telemetry for a docked autonomous security drone."""

    def __init__(self, db: Optional[SecurityDatabase] = None, drone_id: str = DRONE_CONFIG.drone_id) -> None:
        self.db = db
        self.drone_id = drone_id
        self.x: float = DRONE_CONFIG.dock_x
        self.y: float = DRONE_CONFIG.dock_y
        self.altitude_m: float = 0.0
        self.speed_mps: float = 0.0
        self.battery_pct: float = 98.0
        self.heading_deg: float = 0.0
        self.status: str = "DOCKED"
        self.location: str = DRONE_CONFIG.dock_zone
        self._base_time = datetime.now().replace(microsecond=0)

    def reset_to_dock(self, battery_pct: float = 98.0) -> TelemetryRecord:
        """Reset the simulated drone to the central dock."""
        self.x = DRONE_CONFIG.dock_x
        self.y = DRONE_CONFIG.dock_y
        self.altitude_m = 0.0
        self.speed_mps = 0.0
        self.battery_pct = max(0.0, min(100.0, float(battery_pct)))
        self.heading_deg = 0.0
        self.status = "DOCKED"
        self.location = DRONE_CONFIG.dock_zone
        return self.emit(timestamp=self._next_timestamp())

    def _next_timestamp(self, step_seconds: int = 5) -> str:
        self._base_time += timedelta(seconds=step_seconds)
        return self._base_time.isoformat(timespec="seconds")

    def move_to_zone(
        self,
        zone_name: str,
        timestamp: Optional[str] = None,
        altitude_m: float = DRONE_CONFIG.patrol_altitude_m,
        speed_mps: float = DRONE_CONFIG.cruise_speed_mps,
        status: str = "PATROL",
    ) -> TelemetryRecord:
        """Move simulated drone to a named property zone and emit telemetry."""
        zone = PROPERTY_ZONES.get(zone_name)
        if zone is None:
            zone = get_zone_for_coordinates(self.x, self.y)
        return self.move_to_coordinates(
            target_x=zone.center_x,
            target_y=zone.center_y,
            timestamp=timestamp,
            altitude_m=altitude_m,
            speed_mps=speed_mps,
            status=status,
            location_override=zone.name,
        )

    def move_to_coordinates(
        self,
        target_x: float,
        target_y: float,
        timestamp: Optional[str] = None,
        altitude_m: float = DRONE_CONFIG.patrol_altitude_m,
        speed_mps: float = DRONE_CONFIG.cruise_speed_mps,
        status: str = "INVESTIGATING",
        location_override: Optional[str] = None,
    ) -> TelemetryRecord:
        """Update simulated drone coordinates (clamped inside property bounds) and record telemetry."""
        clamped_x, clamped_y = PROPERTY_CONFIG.clamp_coordinates(target_x, target_y)
        dx = clamped_x - self.x
        dy = clamped_y - self.y
        distance = math.hypot(dx, dy)

        if distance > 0.1:
            self.heading_deg = round((math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0, 1)
            drain = max(0.15, (distance / 100.0) * 0.4)
            self.battery_pct = round(max(5.0, self.battery_pct - drain), 2)
        else:
            self.battery_pct = round(max(5.0, self.battery_pct - 0.1), 2)

        self.x = clamped_x
        self.y = clamped_y
        self.altitude_m = round(altitude_m, 1)
        self.speed_mps = round(speed_mps, 1)
        self.status = status
        self.location = location_override or get_zone_for_coordinates(self.x, self.y).name
        return self.emit(timestamp=timestamp or self._next_timestamp())

    def generate_patrol_sweep(self, zones: Optional[List[str]] = None, start_time: Optional[datetime] = None) -> List[TelemetryRecord]:
        """Generate a sequence of patrol telemetry points across key property zones."""
        route = zones or ["Main Gate", "Parking Lot", "Loading Bay", "Warehouse", "Restricted Warehouse Zone", "North Perimeter"]
        if start_time is not None:
            self._base_time = start_time.replace(microsecond=0)
        records: List[TelemetryRecord] = []
        for zone_name in route:
            records.append(self.move_to_zone(zone_name, status="PATROL"))
        return records

    def emit(self, timestamp: Optional[str] = None) -> TelemetryRecord:
        """Create and persist a TelemetryRecord for the current simulated state."""
        ts = timestamp or self._next_timestamp()
        lat, lon = PROPERTY_CONFIG.to_lat_lon(self.x, self.y)
        record = TelemetryRecord(
            telemetry_id=f"TEL-{uuid.uuid4().hex[:10].upper()}",
            drone_id=self.drone_id,
            timestamp=ts,
            x=round(self.x, 2),
            y=round(self.y, 2),
            latitude=lat,
            longitude=lon,
            altitude_m=round(self.altitude_m, 1),
            speed_mps=round(self.speed_mps, 1),
            battery_pct=round(self.battery_pct, 2),
            heading_deg=round(self.heading_deg, 1),
            location=self.location,
            status=self.status,
        )
        if self.db is not None:
            self.db.insert_telemetry(record)
        return record
