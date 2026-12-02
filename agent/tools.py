"""LangChain tools for querying security events, indexed frames, alerts, and investigations."""

from __future__ import annotations

import json
from typing import Any, List, Optional

from langchain_core.tools import tool

from database.db import SecurityDatabase


def create_security_tools(db: SecurityDatabase) -> List[Any]:
    """Build LangChain @tool instances bound to the active SecurityDatabase."""

    @tool
    def search_historical_events(
        object_query: Optional[str] = None,
        location: Optional[str] = None,
        activity: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        limit: int = 25,
    ) -> str:
        """Search logged security events by object keywords (e.g. 'blue truck', 'person'), location, activity, or time range."""
        events = db.query_events(
            object_query=object_query,
            location=location,
            activity=activity,
            start_time=start_time,
            end_time=end_time,
            limit=limit,
        )
        return json.dumps({"count": len(events), "events": events}, default=str)

    @tool
    def retrieve_indexed_frames(
        object_query: Optional[str] = None,
        location: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        limit: int = 25,
    ) -> str:
        """Retrieve indexed video frames from SQLite by object description, location, or timestamp range."""
        frames = db.query_frames(
            object_query=object_query,
            location=location,
            start_time=start_time,
            end_time=end_time,
            limit=limit,
        )
        return json.dumps({"count": len(frames), "frames": frames}, default=str)

    @tool
    def check_security_alerts(
        severity: Optional[str] = None,
        only_unacknowledged: bool = False,
        limit: int = 25,
    ) -> str:
        """Check generated security alerts, optionally filtered by severity (CRITICAL, HIGH, MEDIUM, LOW) or acknowledgement."""
        alerts = db.get_alerts(
            severity=severity,
            only_unacknowledged=only_unacknowledged,
            limit=limit,
        )
        return json.dumps({"count": len(alerts), "alerts": alerts}, default=str)

    @tool
    def generate_incident_summary(
        location: Optional[str] = None,
        date_prefix: Optional[str] = None,
    ) -> str:
        """Generate a concise 1-sentence summary and structured breakdown of today's or a location's security events."""
        start_time = f"{date_prefix}T00:00:00" if date_prefix else None
        end_time = f"{date_prefix}T23:59:59" if date_prefix else None
        events = db.query_events(location=location, start_time=start_time, end_time=end_time, limit=200)
        alerts = db.get_alerts(limit=100)
        if location:
            alerts = [a for a in alerts if location.lower() in a["location"].lower()]
        vehicles = [e for e in events if e["object_category"] == "vehicle"]
        people = [e for e in events if e["object_category"] == "person"]
        critical = [a for a in alerts if a["severity"] in ("CRITICAL", "HIGH")]

        one_sentence = (
            f"Monitored {len(events)} security events ({len(vehicles)} vehicle sightings, "
            f"{len(people)} person detections) with {len(alerts)} alerts "
            f"({len(critical)} high/critical)"
            + (f" near {location}." if location else " across the property.")
        )
        return json.dumps(
            {
                "one_sentence_summary": one_sentence,
                "total_events": len(events),
                "vehicle_events": len(vehicles),
                "person_events": len(people),
                "total_alerts": len(alerts),
                "high_or_critical_alerts": len(critical),
                "locations": sorted({e["location"] for e in events}),
                "sample_events": events[:10],
            },
            default=str,
        )

    @tool
    def get_investigation_status(limit: int = 20) -> str:
        """Retrieve active and historical CCTV incidents, drone dispatch missions, and tracking investigation reports."""
        incidents = db.get_cctv_incidents(limit=limit)
        missions = db.get_missions(limit=limit)
        reports = db.get_investigation_reports(limit=limit)
        return json.dumps(
            {
                "cctv_incidents": incidents,
                "drone_missions": missions,
                "investigation_reports": reports,
            },
            default=str,
        )

    return [
        search_historical_events,
        retrieve_indexed_frames,
        check_security_alerts,
        generate_incident_summary,
        get_investigation_status,
    ]
