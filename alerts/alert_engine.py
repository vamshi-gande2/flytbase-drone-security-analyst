"""Rule evaluation engine that inspects events and persists security alerts."""

from __future__ import annotations

from typing import List, Optional

from alerts.rules import (
    BaseSecurityRule,
    LoiteringRule,
    NighttimeSuspiciousActivityRule,
    PerimeterIntrusionRule,
    RepeatedVehicleRule,
    RestrictedAreaRule,
)
from config import ALERT_RULES_CONFIG, AlertRuleConfig
from database.db import SecurityDatabase
from database.models import SecurityAlert, SecurityEvent


class AlertEngine:
    """Evaluates configurable security rules against logged events."""

    def __init__(
        self,
        db: SecurityDatabase,
        config: AlertRuleConfig = ALERT_RULES_CONFIG,
        rules: Optional[List[BaseSecurityRule]] = None,
    ) -> None:
        self.db = db
        self.config = config
        self.rules: List[BaseSecurityRule] = rules or [
            RestrictedAreaRule(),
            NighttimeSuspiciousActivityRule(),
            LoiteringRule(),
            RepeatedVehicleRule(),
            PerimeterIntrusionRule(),
        ]

    def evaluate_event(self, event: SecurityEvent, persist: bool = True) -> List[SecurityAlert]:
        """Run all configured rules on a single event and optionally persist alerts."""
        triggered: List[SecurityAlert] = []
        for rule in self.rules:
            alert = rule.evaluate(event, self.db, self.config)
            if alert is not None:
                if persist:
                    self.db.insert_alert(alert)
                triggered.append(alert)
        return triggered
