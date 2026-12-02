"""Central configuration for the FlytBase Drone Security Analyst Agent."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class ZoneConfig:
    """Represents a monitored zone within the property perimeter."""

    name: str
    center_x: float
    center_y: float
    radius_m: float
    is_restricted: bool = False
    description: str = ""


@dataclass(frozen=True)
class CameraConfig:
    """Static definition of a simulated perimeter/interior CCTV camera."""

    camera_id: str
    name: str
    location: str
    monitored_zone: str
    x: float
    y: float
    initial_status: str = "ONLINE"


@dataclass(frozen=True)
class AlertRuleConfig:
    """Configurable thresholds for security alert rules."""

    night_start_hour: int = 22
    night_end_hour: int = 5
    loitering_dwell_threshold: int = 2
    repeated_vehicle_threshold: int = 2
    repeated_vehicle_window_hours: int = 24
    low_battery_threshold: float = 20.0


@dataclass(frozen=True)
class DroneConfig:
    """Simulation constants for the docked security drone."""

    drone_id: str = "DRONE-FLYT-01"
    dock_x: float = 500.0
    dock_y: float = 500.0
    dock_zone: str = "Docking Station"
    cruise_speed_mps: float = 14.0
    patrol_altitude_m: float = 35.0
    min_dispatch_battery_pct: float = 20.0
    search_radius_m: float = 45.0
    max_lost_target_search_steps: int = 3


@dataclass(frozen=True)
class PropertyConfig:
    """Property boundary and coordinate conversion configuration."""

    name: str = "FlytBase Logistics & Tech Campus"
    min_x: float = 0.0
    max_x: float = 1000.0
    min_y: float = 0.0
    max_y: float = 1000.0
    origin_lat: float = 37.421999
    origin_lon: float = -122.084057

    def clamp_coordinates(self, x: float, y: float) -> Tuple[float, float]:
        """Clamp simulated coordinates to keep the drone inside property bounds."""
        clamped_x = max(self.min_x + 5.0, min(self.max_x - 5.0, float(x)))
        clamped_y = max(self.min_y + 5.0, min(self.max_y - 5.0, float(y)))
        return round(clamped_x, 2), round(clamped_y, 2)

    def to_lat_lon(self, x: float, y: float) -> Tuple[float, float]:
        """Convert local property meters (x, y) into realistic WGS84 coordinates."""
        lat = self.origin_lat + (y / 111_320.0)
        lon = self.origin_lon + (x / (111_320.0 * math.cos(math.radians(self.origin_lat))))
        return round(lat, 6), round(lon, 6)


PROPERTY_ZONES: Dict[str, ZoneConfig] = {
    "Main Gate": ZoneConfig(
        name="Main Gate",
        center_x=150.0,
        center_y=120.0,
        radius_m=95.0,
        is_restricted=False,
        description="Primary vehicle and visitor entry checkpoint.",
    ),
    "Parking Lot": ZoneConfig(
        name="Parking Lot",
        center_x=310.0,
        center_y=210.0,
        radius_m=110.0,
        is_restricted=False,
        description="Employee and delivery staging parking zone.",
    ),
    "Loading Bay": ZoneConfig(
        name="Loading Bay",
        center_x=480.0,
        center_y=320.0,
        radius_m=95.0,
        is_restricted=False,
        description="Freight unloading and logistics bay.",
    ),
    "Warehouse": ZoneConfig(
        name="Warehouse",
        center_x=720.0,
        center_y=520.0,
        radius_m=120.0,
        is_restricted=False,
        description="General warehouse exterior corridor.",
    ),
    "Restricted Warehouse Zone": ZoneConfig(
        name="Restricted Warehouse Zone",
        center_x=830.0,
        center_y=760.0,
        radius_m=105.0,
        is_restricted=True,
        description="High-security vault and sensitive inventory wing.",
    ),
    "North Perimeter": ZoneConfig(
        name="North Perimeter",
        center_x=450.0,
        center_y=880.0,
        radius_m=110.0,
        is_restricted=False,
        description="Northern fence line and service road.",
    ),
    "South Fence": ZoneConfig(
        name="South Fence",
        center_x=680.0,
        center_y=110.0,
        radius_m=95.0,
        is_restricted=False,
        description="Southern boundary fence monitoring corridor.",
    ),
    "Docking Station": ZoneConfig(
        name="Docking Station",
        center_x=500.0,
        center_y=500.0,
        radius_m=60.0,
        is_restricted=False,
        description="Central FlytBase automated drone dock.",
    ),
}

CCTV_CAMERAS: List[CameraConfig] = [
    CameraConfig("CAM-01", "Camera 1 - Main Gate", "Main Gate", "Main Gate", 145.0, 125.0),
    CameraConfig("CAM-02", "Camera 2 - Loading Bay", "Loading Bay", "Loading Bay", 475.0, 325.0),
    CameraConfig("CAM-03", "Camera 3 - Parking Lot", "Parking Lot", "Parking Lot", 315.0, 215.0),
    CameraConfig("CAM-04", "Camera 4 - North Perimeter", "North Perimeter", "North Perimeter", 455.0, 875.0),
    CameraConfig(
        "CAM-05",
        "Camera 5 - Restricted Warehouse",
        "Restricted Warehouse Zone",
        "Restricted Warehouse Zone",
        825.0,
        755.0,
    ),
    CameraConfig("CAM-06", "Camera 6 - South Fence", "South Fence", "South Fence", 675.0, 115.0),
]

PROPERTY_CONFIG = PropertyConfig()
ALERT_RULES_CONFIG = AlertRuleConfig()
DRONE_CONFIG = DroneConfig()

DATA_DIR = BASE_DIR / "data"
ASSETS_DIR = BASE_DIR / "assets"
GENERATED_FRAMES_DIR = ASSETS_DIR / "generated_frames"
REPORTS_DIR = BASE_DIR / "reports"

DEFAULT_DB_PATH = Path(os.getenv("DRONE_DB_PATH", str(DATA_DIR / "security_analyst.db")))
if not DEFAULT_DB_PATH.is_absolute():
    DEFAULT_DB_PATH = BASE_DIR / DEFAULT_DB_PATH

ENABLE_REAL_VLM = os.getenv("ENABLE_REAL_VLM", "false").strip().lower() == "true"
BLIP_MODEL_ID = os.getenv("BLIP_MODEL_ID", "Salesforce/blip-image-captioning-base")


def get_zone_for_coordinates(x: float, y: float) -> ZoneConfig:
    """Return the closest monitored property zone for given (x, y) coordinates."""
    best_zone = PROPERTY_ZONES["Docking Station"]
    best_dist = float("inf")
    for zone in PROPERTY_ZONES.values():
        dist = math.hypot(x - zone.center_x, y - zone.center_y)
        if dist < best_dist:
            best_dist = dist
            best_zone = zone
    return best_zone
