"""Definitions for all 8 required demonstration scenarios."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class ScenarioDefinition:
    scenario_id: int
    title: str
    description: str
    expected_outcome: str


SCENARIO_CATALOG: List[ScenarioDefinition] = [
    ScenarioDefinition(
        1,
        "Scenario 1: Blue Ford Pickup at Main Gate (10:00 AM)",
        "A blue Ford F150 pickup enters the Main Gate at 10:00 AM.",
        "Frame indexed, vehicle event logged, telemetry associated with Main Gate.",
    ),
    ScenarioDefinition(
        2,
        "Scenario 2: Repeated Blue Ford Sighting (2:00 PM)",
        "The same blue Ford F150 appears again at 2:00 PM near the Main Gate.",
        "RepeatedVehicleRule triggers MEDIUM alert; query 'blue truck' returns both events.",
    ),
    ScenarioDefinition(
        3,
        "Scenario 3: Person Walking Near Warehouse",
        "A person walks near the Warehouse exterior corridor during daytime patrol.",
        "Person event logged and indexed at Warehouse.",
    ),
    ScenarioDefinition(
        4,
        "Scenario 4: Restricted Warehouse Entry at Midnight",
        "A person enters the Restricted Warehouse Zone at 00:01 AM (midnight).",
        "RestrictedAreaRule (CRITICAL) and NighttimeSuspiciousActivityRule (HIGH) alerts generated.",
    ),
    ScenarioDefinition(
        5,
        "Scenario 5: CCTV Priority (Camera 5 vs Camera 1)",
        "Camera 5 detects restricted-area entry while Camera 1 detects ordinary suspicious activity.",
        "Drone dispatch prioritizes Camera 5 restricted-area incident over Camera 1.",
    ),
    ScenarioDefinition(
        6,
        "Scenario 6: Parallel CCTV Analysis & Drone Prep",
        "CCTV footage analysis and drone dispatch preparation execute concurrently.",
        "Concurrent execution timestamps overlap; total wall time < sequential sum.",
    ),
    ScenarioDefinition(
        7,
        "Scenario 7: Drone Investigation & Object Tracking",
        "Drone reaches the suspicious zone and tracks Person-001 inside property boundaries.",
        "Tracking points, frames, and investigation report persisted.",
    ),
    ScenarioDefinition(
        8,
        "Scenario 8: Lost Target Search & Termination",
        "Drone loses visual contact, searches briefly around last known location, then stops and notifies security.",
        "Bounded search stops after max sweeps; last known position saved; HIGH security alert & report created.",
    ),
]
