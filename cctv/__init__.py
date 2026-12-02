"""CCTV network and parallel incident management package."""

from cctv.camera_network import CCTVCamera, CCTVNetwork
from cctv.incident_manager import ParallelIncidentManager

__all__ = ["CCTVCamera", "CCTVNetwork", "ParallelIncidentManager"]
