"""Tests for CCTV priority, parallel investigation processing, dispatch, tracking, and lost-target search."""

from simulation.orchestrator import SecurityOrchestrator


def test_parallel_investigation_execution(orch: SecurityOrchestrator) -> None:
    orch.incident_manager.simulated_task_delay_s = 0.08
    res = orch.run_scenario(6, base_date="2026-12-02")
    cctv_ms = res["cctv_analysis"]["elapsed_ms"]
    drone_ms = res["drone_readiness"]["elapsed_ms"]
    wall_ms = res["parallel_wall_ms"]

    # Concurrent execution should complete significantly faster than strict sequential sum
    assert wall_ms < (cctv_ms + drone_ms) * 0.85
    assert res["incident"].cctv_analysis_started_at is not None
    assert res["incident"].drone_prep_started_at is not None


def test_cctv_priority_restricted_beats_ordinary(orch: SecurityOrchestrator) -> None:
    res = orch.run_scenario(5, base_date="2026-12-02")
    decision = res["dispatch_decision"]
    selected = decision["selected_incident"]
    deferred = decision["deferred_incidents"]

    assert selected.camera_id == "CAM-05"
    assert selected.is_restricted_zone is True
    assert len(deferred) == 1
    assert deferred[0].camera_id == "CAM-01"
    assert decision["mission"].target_location == "Restricted Warehouse Zone"


def test_drone_object_tracking_scenario_7(orch: SecurityOrchestrator) -> None:
    res = orch.run_scenario(7, base_date="2026-12-02")
    trk = res["tracking_res"]
    assert trk["tracking_id"].startswith("Person-")
    assert len(trk["points"]) >= 4
    assert trk["report"].outcome == "TRACKED_AND_RESOLVED"
    assert trk["report"].security_notified is False


def test_lost_target_search_and_termination_scenario_8(orch: SecurityOrchestrator) -> None:
    res = orch.run_scenario(8, base_date="2026-12-02")
    trk = res["tracking_res"]
    statuses = [p.status for p in trk["points"]]

    assert "VISUAL_LOST" in statuses
    assert "SEARCHING" in statuses
    assert "SEARCH_TERMINATED" in statuses
    assert trk["report"].outcome == "TARGET_LOST_SEARCH_TERMINATED"
    assert trk["report"].security_notified is True

    alerts = orch.db.get_alerts(severity="HIGH")
    assert any(a["rule_name"] == "LostTargetSecurityNotification" for a in alerts)
