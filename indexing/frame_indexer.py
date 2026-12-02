"""Frame-by-frame SQLite indexing and multi-criteria search service."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from database.db import SecurityDatabase
from database.models import FrameRecord, SecurityEvent
from vision.vlm_analyzer import VLMAnalysisResult


class FrameIndexer:
    """Indexes individual video frames and structured security events into SQLite."""

    def __init__(self, db: SecurityDatabase) -> None:
        self.db = db

    def index_frame_and_event(
        self,
        frame_id: str,
        timestamp: str,
        location: str,
        analysis: VLMAnalysisResult,
        telemetry_id: Optional[str] = None,
        image_path: Optional[str] = None,
        tracking_id: Optional[str] = None,
        event_id: Optional[str] = None,
    ) -> SecurityEvent:
        """Persist a frame record and its corresponding structured security event."""
        frame = FrameRecord(
            frame_id=frame_id,
            timestamp=timestamp,
            location=location,
            description=analysis.description,
            objects_detected=analysis.objects_detected,
            source=analysis.source,
            telemetry_id=telemetry_id,
            image_path=image_path,
            is_real_model=analysis.is_real_model,
        )
        self.db.insert_frame(frame)

        event = SecurityEvent(
            event_id=event_id or f"EVT-{uuid.uuid4().hex[:10].upper()}",
            frame_id=frame_id,
            timestamp=timestamp,
            object_category=analysis.object_category,
            object_attributes=analysis.object_attributes,
            location=location,
            activity=analysis.activity,
            description=analysis.description,
            source=analysis.source,
            confidence=analysis.confidence,
            tracking_id=tracking_id,
        )
        self.db.insert_event(event)
        return event

    def search_frames(
        self,
        object_query: Optional[str] = None,
        location: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Query indexed frames by object keywords, location, and/or time window."""
        return self.db.query_frames(
            object_query=object_query,
            location=location,
            start_time=start_time,
            end_time=end_time,
            limit=limit,
        )

    def search_events(
        self,
        object_query: Optional[str] = None,
        location: Optional[str] = None,
        activity: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        tracking_id: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Query logged security events by object, location, activity, tracking ID, or time."""
        return self.db.query_events(
            object_query=object_query,
            location=location,
            activity=activity,
            start_time=start_time,
            end_time=end_time,
            tracking_id=tracking_id,
            limit=limit,
        )
