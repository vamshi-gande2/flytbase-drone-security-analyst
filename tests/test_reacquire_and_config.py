"""Additional tests for lost-target reacquisition and configurable alert thresholds."""

from pathlib import Path

from alerts.alert_engine import AlertEngine
from config import AlertRuleConfig
from simulation.orchestrator import SecurityOrchestrator


def test_lost_target_reacquisition_resumes_tracking(orch: SecurityOrchestrator) -> None:
    inc_res = orch.incident_manager.handle_detection(
        camera_id="CAM-03",
        detection_type="suspicious_activity",
        description="Person moving across Parking Lot",
        timestamp="2026-12-02T22:15:00",
    )
    mission = orch.dispatcher.dispatch_for_incident(inc_res["incident"])
    trk = orch.tracker.track_target(
        mission=mission,
        object_category="person",
        lose_visual_after_step=1,
        reacquire_during_search=True,
        render_frames=False,
    )
    statuses = [p.status for p in trk["points"]]
    assert "VISUAL_LOST" in statuses
    assert "TRACKING_RESUMED" in statuses
    assert trk["report"].outcome == "TARGET_REACQUIRED_AND_TRACKED"
    assert trk["report"].security_notified is False


def test_configurable_repeated_vehicle_threshold(tmp_path: Path) -> None:
    orch = SecurityOrchestrator(db_path=tmp_path / "cfg_test.db", render_images=False)
    orch.alert_engine = AlertEngine(
        db=orch.db,
        config=AlertRuleConfig(repeated_vehicle_threshold=3),
    )
    orch.run_scenario(1, base_date="2026-12-02")
    out2 = orch.run_scenario(2, base_date="2026-12-02")
    # With threshold=3, 2nd sighting should NOT trigger RepeatedVehicleRule yet
    assert all(a.rule_name != "RepeatedVehicleRule" for a in out2["alerts"])
    out3 = orch.process_drone_frame(
        frame_text="Blue Ford F150 pickup truck spotted at Main Gate third time",
        location="Main Gate",
        timestamp="2026-12-02T16:00:00",
        tracking_id="Vehicle-001",
    )
    assert any(a.rule_name == "RepeatedVehicleRule" for a in out3["alerts"])
