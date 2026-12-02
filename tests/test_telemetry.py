"""Tests for drone telemetry generation, boundary clamping, and zone association."""

from config import PROPERTY_CONFIG
from simulation.orchestrator import SecurityOrchestrator


def test_telemetry_generation_and_zone_association(orch: SecurityOrchestrator) -> None:
    tel = orch.telemetry.move_to_zone("Main Gate", timestamp="2026-12-02T10:00:00")
    assert tel.location == "Main Gate"
    assert tel.altitude_m > 0
    assert tel.speed_mps > 0
    assert 0.0 < tel.battery_pct <= 100.0
    assert tel.latitude != 0.0 and tel.longitude != 0.0

    rows = orch.db.get_telemetry(limit=10)
    assert len(rows) == 1
    assert rows[0]["telemetry_id"] == tel.telemetry_id


def test_telemetry_stays_within_property_boundary(orch: SecurityOrchestrator) -> None:
    tel = orch.telemetry.move_to_coordinates(target_x=2500.0, target_y=-300.0, timestamp="2026-12-02T10:05:00")
    assert PROPERTY_CONFIG.min_x <= tel.x <= PROPERTY_CONFIG.max_x
    assert PROPERTY_CONFIG.min_y <= tel.y <= PROPERTY_CONFIG.max_y
