# Testing & Quality Assurance Documentation

## 1. Test Environment
- **OS:** Windows (Python 3.14.5)
- **Test Runner:** `pytest 9.2.0`
- **Database Isolation:** Each test runs against an isolated temporary SQLite database (`tmp_path`) via `tests/conftest.py`.
- **Execution Command:** `.\.venv\Scripts\python.exe -m pytest -v --tb=short`

## 2. Test Cases, Expected Outputs, and Actual Outcomes

| # | Test File & Function | Scenario / Requirement Covered | Expected Output | Actual Measured Outcome |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `test_telemetry.py::test_telemetry_generation_and_zone_association` | Drone telemetry generation & zone mapping | Valid coordinates, altitude, speed, battery, lat/lon, and `Main Gate` zone persisted in SQLite | **PASSED** |
| 2 | `test_telemetry.py::test_telemetry_stays_within_property_boundary` | Bounded simulation geofence | Out-of-bounds target `(2500, -300)` clamped inside `[0, 1000]` | **PASSED** |
| 3 | `test_indexing_and_logging.py::test_simulated_vs_real_vlm_distinction` | Modular VLM tagging | `source == 'simulated_vlm'`, `is_real_model == False`, vehicle attributes extracted | **PASSED** |
| 4 | `test_indexing_and_logging.py::test_event_logging_and_frame_indexing_search` | Required event fields + object & time search | All 11 required event fields saved; `"blue truck"` & afternoon queries return exact hits | **PASSED** |
| 5 | `test_alerts.py::test_restricted_area_and_nighttime_alerts` | Scenario 4: Midnight restricted-area entry | `RestrictedAreaRule` (`CRITICAL`) and `NighttimeSuspiciousActivityRule` (`HIGH`) raised | **PASSED** |
| 6 | `test_alerts.py::test_loitering_detection_alert` | Loitering rule | `LoiteringRule` triggers `HIGH`/`MEDIUM` alert | **PASSED** |
| 7 | `test_alerts.py::test_repeated_vehicle_detection_alert` | Scenarios 1 & 2: Repeated blue truck | Second sighting triggers `RepeatedVehicleRule` (`MEDIUM`) citing 2 sightings | **PASSED** |
| 8 | `test_cctv_dispatch_and_tracking.py::test_parallel_investigation_execution` | Scenario 6: Parallel CCTV + drone prep | Wall-clock time < 85% of sequential sum (`cctv_ms + drone_ms`); overlapping timestamps | **PASSED** |
| 9 | `test_cctv_dispatch_and_tracking.py::test_cctv_priority_restricted_beats_ordinary` | Scenario 5: Camera 5 vs Camera 1 priority | `CAM-05` (`Restricted Warehouse Zone`) dispatched while `CAM-01` deferred | **PASSED** |
| 10 | `test_cctv_dispatch_and_tracking.py::test_drone_object_tracking_scenario_7` | Scenario 7: Bounded object tracking | Anonymous `Person-001` tracked across waypoints; report `TRACKED_AND_RESOLVED` | **PASSED** |
| 11 | `test_cctv_dispatch_and_tracking.py::test_lost_target_search_and_termination_scenario_8` | Scenario 8: Lost visual contact & termination | Bounded search sweeps run, search stops, last known coords saved, `HIGH` alert & report created | **PASSED** |
| 12 | `test_reacquire_and_config.py::test_lost_target_reacquisition_resumes_tracking` | Target reacquired during local search | Search transitions to `TRACKING_RESUMED` with `TARGET_REACQUIRED_AND_TRACKED` | **PASSED** |
| 13 | `test_reacquire_and_config.py::test_configurable_repeated_vehicle_threshold` | Configurable rule thresholds | With threshold=3, 2nd sighting does not alert; 3rd sighting triggers `RepeatedVehicleRule` | **PASSED** |
| 14 | `test_agent_and_scale.py::test_agent_required_questions_and_followup_context` | LangChain tools + follow-up context | All 5 required questions + contextual follow-up answered accurately via SQLite tools | **PASSED** |
| 15 | `test_agent_and_scale.py::test_large_scale_frame_indexing_performance` | 5,000-frame SQLite + FTS5 benchmark | 5,000 frames/events indexed and `"blue truck"` queried in < 1,000 ms | **PASSED** |

## 3. Summary Pytest & Scale Benchmark Results
- **Total Tests Executed:** 15
- **Passed:** 15 (100%)
- **Failed:** 0
- **Total Execution Time:** `3.23s`
- **5,000-Frame Scale Benchmark (Measured):**
  - Batch insert (5,000 frames + 5,000 events into SQLite + FTS5): **201.54 ms**
  - FTS5 object query (`"blue truck"`, 202 matches): **7.91 ms**
  - B-tree time + location query (`"Main Gate"` 08:00–14:00, 291 matches): **7.84 ms**
