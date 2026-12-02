"""Tests for VLM analysis, event logging fields, frame indexing, and search."""

from simulation.orchestrator import SecurityOrchestrator
from vision.vlm_analyzer import SimulatedVLMAnalyzer


def test_simulated_vs_real_vlm_distinction() -> None:
    sim = SimulatedVLMAnalyzer()
    res = sim.analyze_frame(
        frame_text="Blue Ford F150 pickup truck entering main gate",
        location="Main Gate",
        timestamp="2026-12-02T10:00:00",
    )
    assert res.source == "simulated_vlm"
    assert res.is_real_model is False
    assert res.object_category == "vehicle"
    assert res.object_attributes.get("color") == "blue"


def test_event_logging_and_frame_indexing_search(orch: SecurityOrchestrator) -> None:
    orch.run_scenario(1, base_date="2026-12-02")
    orch.run_scenario(3, base_date="2026-12-02")

    events = orch.db.get_events(limit=20)
    assert len(events) == 2
    required_keys = {
        "event_id",
        "frame_id",
        "timestamp",
        "object_category",
        "object_attributes",
        "location",
        "activity",
        "description",
        "source",
        "confidence",
        "tracking_id",
    }
    assert required_keys.issubset(events[0].keys())

    # Object search: "blue truck"
    truck_frames = orch.indexer.search_frames(object_query="blue truck")
    assert len(truck_frames) == 1
    assert truck_frames[0]["location"] == "Main Gate"

    truck_events = orch.indexer.search_events(object_query="blue truck")
    assert len(truck_events) == 1
    assert truck_events[0]["tracking_id"] == "Vehicle-001"

    # Timestamp search
    afternoon = orch.indexer.search_events(
        start_time="2026-12-02T14:00:00",
        end_time="2026-12-02T18:00:00",
    )
    assert len(afternoon) == 1
    assert afternoon[0]["location"] == "Warehouse"
