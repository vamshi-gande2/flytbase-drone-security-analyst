"""Simulated CCTV camera network around the monitored property."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from config import CCTV_CAMERAS, PROPERTY_ZONES, CameraConfig


@dataclass
class CCTVCamera:
    """Mutable runtime representation of a property CCTV camera."""

    camera_id: str
    name: str
    location: str
    monitored_zone: str
    x: float
    y: float
    status: str = "ONLINE"
    simulated_detections: List[Dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_config(cls, cfg: CameraConfig) -> "CCTVCamera":
        return cls(
            camera_id=cfg.camera_id,
            name=cfg.name,
            location=cfg.location,
            monitored_zone=cfg.monitored_zone,
            x=cfg.x,
            y=cfg.y,
            status=cfg.initial_status,
        )

    @property
    def is_restricted_zone(self) -> bool:
        zone = PROPERTY_ZONES.get(self.monitored_zone)
        return bool(zone and zone.is_restricted) or ("restricted" in self.monitored_zone.lower())


class CCTVNetwork:
    """Manages all simulated CCTV cameras on the property."""

    def __init__(self) -> None:
        self.cameras: Dict[str, CCTVCamera] = {
            cfg.camera_id: CCTVCamera.from_config(cfg) for cfg in CCTV_CAMERAS
        }

    def get_camera(self, camera_id: str) -> CCTVCamera:
        if camera_id not in self.cameras:
            raise KeyError(f"Unknown CCTV camera ID: {camera_id}")
        return self.cameras[camera_id]

    def list_cameras(self) -> List[CCTVCamera]:
        return list(self.cameras.values())

    def record_detection(
        self,
        camera_id: str,
        detection_type: str,
        description: str,
        timestamp: str,
        object_category: str = "person",
    ) -> Dict[str, Any]:
        cam = self.get_camera(camera_id)
        cam.status = "ALERT"
        detection = {
            "camera_id": cam.camera_id,
            "camera_name": cam.name,
            "location": cam.location,
            "monitored_zone": cam.monitored_zone,
            "timestamp": timestamp,
            "detection_type": detection_type,
            "description": description,
            "object_category": object_category,
            "is_restricted_zone": cam.is_restricted_zone,
            "x": cam.x,
            "y": cam.y,
        }
        cam.simulated_detections.append(detection)
        return detection

    def clear_camera_alert(self, camera_id: str) -> None:
        cam = self.get_camera(camera_id)
        cam.status = "ONLINE"
