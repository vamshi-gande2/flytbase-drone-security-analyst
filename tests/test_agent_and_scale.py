"""Tests for LangChain Security Analyst Agent QA, follow-up context, and scale benchmark."""

from simulation.orchestrator import SecurityOrchestrator


def test_agent_required_questions_and_followup_context(orch: SecurityOrchestrator) -> None:
    orch.run_all_scenarios(reset_first=True, base_date="2026-12-02")

    q1 = orch.agent.ask("What happened near the main gate today?")
    assert "Main Gate" in q1.answer
    assert "search_historical_events" in q1.tools_used

    q2 = orch.agent.ask("How many times did the blue truck enter?")
    assert "2 time(s)" in q2.answer

    # Follow-up question relying on conversational context memory
    q_followup = orch.agent.ask("What objects were in the video there?")
    assert "Main Gate" in q_followup.answer or "Ford F150" in q_followup.answer

    q3 = orch.agent.ask("Show restricted-area incidents.")
    assert "Restricted Warehouse Zone" in q3.answer

    q4 = orch.agent.ask("Which vehicles visited today?")
    assert "Ford F150" in q4.answer

    q5 = orch.agent.ask("Summarize today's security events.")
    assert "Executive Summary" in q5.answer


def test_large_scale_frame_indexing_performance(orch: SecurityOrchestrator) -> None:
    bench = orch.run_scale_benchmark(num_frames=5000)
    assert bench["frames_indexed"] == 5000
    assert bench["events_logged"] == 5000
    assert bench["blue_truck_matches"] == 200
    assert bench["blue_truck_query_ms"] < 1000.0
    assert bench["time_location_matches"] > 0
