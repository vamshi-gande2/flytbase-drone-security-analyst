"""Tests for configurable security alert rules and severities."""

from simulation.orchestrator import SecurityOrchestrator


def test_restricted_area_and_nighttime_alerts(orch: SecurityOrchestrator) -> None:
    out = orch.run_scenario(4, base_date="2026-12-02")
    alerts = out["alerts"]
    severities = {a.severity for a in alerts}
    rules = {a.rule_name for a in alerts}
    assert "RestrictedAreaRule" in rules
    assert "NighttimeSuspiciousActivityRule" in rules
    assert "CRITICAL" in severities
    assert "HIGH" in severities


def test_loitering_detection_alert(orch: SecurityOrchestrator) -> None:
    out = orch.process_drone_frame(
        frame_text="Person loitering near main gate after hours",
        location="Main Gate",
        timestamp="2026-12-02T23:30:00",
    )
    rules = {a.rule_name for a in out["alerts"]}
    assert "LoiteringRule" in rules
    assert any(a.severity in ("MEDIUM", "HIGH") for a in out["alerts"])


def test_repeated_vehicle_detection_alert(orch: SecurityOrchestrator) -> None:
    orch.run_scenario(1, base_date="2026-12-02")
    out2 = orch.run_scenario(2, base_date="2026-12-02")
    rules = {a.rule_name for a in out2["alerts"]}
    assert "RepeatedVehicleRule" in rules
    rep_alert = next(a for a in out2["alerts"] if a.rule_name == "RepeatedVehicleRule")
    assert rep_alert.severity == "MEDIUM"
    assert "2 times" in rep_alert.event_details
