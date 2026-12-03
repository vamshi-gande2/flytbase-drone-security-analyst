"""Streamlit Security Operations Dashboard for FlytBase Drone Security Analyst Agent."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from config import BLIP_MODEL_ID, PROPERTY_CONFIG, PROPERTY_ZONES
from simulation.orchestrator import SecurityOrchestrator
from simulation.scenarios import SCENARIO_CATALOG
from vision.vlm_analyzer import VLM_SELECTION_RATIONALE

st.set_page_config(
    page_title="FlytBase Drone Security Analyst",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def get_orchestrator() -> SecurityOrchestrator:
    orch = SecurityOrchestrator(use_real_vlm=False, render_images=True)
    # Seed realistic initial data on first startup so the dashboard is immediately useful
    counts = orch.db.get_counts()
    if counts["frames"] == 0 and counts["events"] == 0:
        orch.run_all_scenarios(reset_first=True)
    return orch


def build_property_map(orch: SecurityOrchestrator) -> go.Figure:
    """Create an interactive 2D property map showing zones, CCTV cameras, drone path, and tracking points."""
    fig = go.Figure()

    # Property perimeter boundary
    fig.add_shape(
        type="rect",
        x0=PROPERTY_CONFIG.min_x,
        y0=PROPERTY_CONFIG.min_y,
        x1=PROPERTY_CONFIG.max_x,
        y1=PROPERTY_CONFIG.max_y,
        line=dict(color="#64748b", width=2, dash="dash"),
    )

    # Zones
    for z in PROPERTY_ZONES.values():
        color = "rgba(239, 68, 68, 0.18)" if z.is_restricted else "rgba(59, 130, 246, 0.12)"
        border = "#ef4444" if z.is_restricted else "#3b82f6"
        fig.add_shape(
            type="circle",
            x0=z.center_x - z.radius_m,
            y0=z.center_y - z.radius_m,
            x1=z.center_x + z.radius_m,
            y1=z.center_y + z.radius_m,
            fillcolor=color,
            line=dict(color=border, width=1.5),
        )
        fig.add_annotation(
            x=z.center_x,
            y=z.center_y + z.radius_m * 0.72,
            text=f"<b>{z.name}</b>" + (" *" if z.is_restricted else ""),
            showarrow=False,
            font=dict(size=9, color="#fca5a5" if z.is_restricted else "#cbd5e1"),
        )

    # CCTV cameras
    cams = orch.cctv.list_cameras()
    fig.add_trace(
        go.Scatter(
            x=[c.x for c in cams],
            y=[c.y for c in cams],
            mode="markers+text",
            name="CCTV Cameras",
            text=[c.camera_id for c in cams],
            textposition="bottom center",
            marker=dict(
                size=12,
                symbol="square",
                color=["#ef4444" if c.status == "ALERT" else "#10b981" for c in cams],
                line=dict(width=1, color="#ffffff"),
            ),
            hovertext=[f"{c.name} ({c.status})" for c in cams],
        )
    )

    # Drone telemetry trajectory
    tel = list(reversed(orch.db.get_telemetry(limit=60)))
    if tel:
        fig.add_trace(
            go.Scatter(
                x=[t["x"] for t in tel],
                y=[t["y"] for t in tel],
                mode="lines+markers",
                name="Drone Telemetry Path",
                line=dict(color="#38bdf8", width=2),
                marker=dict(size=6, color="#38bdf8"),
                hovertext=[f"{t['timestamp']} | {t['location']} ({t['status']})" for t in tel],
            )
        )
        latest = tel[-1]
        fig.add_trace(
            go.Scatter(
                x=[latest["x"]],
                y=[latest["y"]],
                mode="markers+text",
                name="Current Drone Position",
                text=[f"DRONE ({latest['battery_pct']}%)"],
                textposition="top center",
                marker=dict(size=16, symbol="diamond", color="#f59e0b", line=dict(width=2, color="#ffffff")),
            )
        )

    # Tracking history
    pts = orch.db.get_tracking_history(limit=100)
    if pts:
        fig.add_trace(
            go.Scatter(
                x=[p["x"] for p in pts],
                y=[p["y"] for p in pts],
                mode="lines+markers",
                name="Tracked Target Path",
                line=dict(color="#f43f5e", width=2, dash="dot"),
                marker=dict(size=7, color="#f43f5e"),
                hovertext=[f"{p['tracking_id']} | {p['status']} @ {p['location']}" for p in pts],
            )
        )

    fig.update_layout(
        title=dict(text="Property Security Map (1000m x 1000m, * = Restricted)", x=0.0, y=0.97),
        xaxis=dict(title="East-West (meters)", range=[-30, 1030]),
        yaxis=dict(title="South-North (meters)", range=[-30, 1030], scaleanchor="x", scaleratio=1),
        height=540,
        margin=dict(l=20, r=20, t=55, b=95),
        template="plotly_dark",
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="center", x=0.5),
    )
    return fig


def render_overview(orch: SecurityOrchestrator) -> None:
    st.header("Overview Dashboard")
    counts = orch.db.get_counts()
    latest_tel = orch.db.get_latest_telemetry()

    r1_c1, r1_c2, r1_c3 = st.columns(3)
    r1_c1.metric("Indexed Frames", counts["frames"])
    r1_c2.metric("Logged Events", counts["events"])
    r1_c3.metric("Security Alerts", counts["alerts"], delta=f"{counts['critical_alerts']} critical", delta_color="inverse")

    r2_c1, r2_c2, r2_c3 = st.columns(3)
    r2_c1.metric("CCTV Incidents", counts["cctv_incidents"])
    r2_c2.metric("Drone Missions", counts["drone_missions"])
    r2_c3.metric(
        "Drone Battery",
        f"{latest_tel['battery_pct']}%" if latest_tel else "N/A",
        delta=latest_tel["status"] if latest_tel else "DOCKED",
    )

    col_map, col_alerts = st.columns([3, 2])
    with col_map:
        st.plotly_chart(build_property_map(orch), use_container_width=True)
    with col_alerts:
        st.subheader("Latest Security Alerts")
        alerts = orch.db.get_alerts(limit=8)
        if not alerts:
            st.info("No alerts recorded.")
        else:
            for al in alerts:
                sev = al["severity"]
                badge = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🟢"}.get(sev, "⚪")
                with st.expander(f"{badge} [{sev}] {al['location']} — {al['timestamp']}", expanded=(sev == "CRITICAL")):
                    st.write(f"**Rule:** `{al['rule_name']}`")
                    st.write(al["event_details"])
                    st.caption(f"Action: {al['recommended_action']}")

    st.subheader("Recent Indexed Events")
    events = orch.db.get_events(limit=10)
    if events:
        df = pd.DataFrame(events)[
            ["event_id", "frame_id", "timestamp", "object_category", "location", "activity", "source", "tracking_id", "description"]
        ]
        st.dataframe(df, use_container_width=True, hide_index=True)


def render_live_simulation(orch: SecurityOrchestrator) -> None:
    st.header("Live Monitoring Simulation & Scenarios 1–8")
    st.markdown(
        "Run individual required demonstration scenarios, trigger custom drone frame events, "
        "or execute the full 8-scenario end-to-end suite."
    )

    top_a, top_b, top_c = st.columns(3)
    if top_a.button("Run All 8 Scenarios (Fresh Demo)", type="primary", use_container_width=True):
        orch.run_all_scenarios(reset_first=True)
        st.success("All 8 scenarios executed and persisted to SQLite.")
        st.rerun()
    if top_b.button("Run Drone Patrol Sweep", use_container_width=True):
        records = orch.telemetry.generate_patrol_sweep()
        st.success(f"Generated {len(records)} patrol telemetry checkpoints.")
        st.rerun()
    if top_c.button("Reset Simulation Database", use_container_width=True):
        orch.reset_workspace()
        st.warning("Database cleared and drone returned to dock.")
        st.rerun()

    st.subheader("Individual Demonstration Scenarios")
    cols = st.columns(2)
    for idx, scen in enumerate(SCENARIO_CATALOG):
        with cols[idx % 2]:
            with st.container(border=True):
                st.markdown(f"**{scen.title}**")
                st.caption(scen.description)
                st.write(f"*Expected:* {scen.expected_outcome}")
                if st.button(f"Run Scenario {scen.scenario_id}", key=f"btn_scen_{scen.scenario_id}"):
                    res = orch.run_scenario(scen.scenario_id)
                    st.success(f"Scenario {scen.scenario_id} completed.")
                    st.json(res, expanded=False)

    st.subheader("Custom Drone Frame Simulation")
    with st.form("custom_frame_form"):
        f_col1, f_col2, f_col3 = st.columns(3)
        custom_loc = f_col1.selectbox("Zone / Location", list(PROPERTY_ZONES.keys()))
        custom_time = f_col2.text_input("Timestamp (ISO)", value=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
        custom_track = f_col3.text_input("Tracking ID (optional)", value="")
        custom_desc = st.text_input(
            "Simulated Frame Description",
            value="Blue Ford F150 pickup truck entering main gate",
        )
        submitted = st.form_submit_button("Process & Index Simulated Frame")
        if submitted:
            out = orch.process_drone_frame(
                frame_text=custom_desc,
                location=custom_loc,
                timestamp=custom_time,
                tracking_id=custom_track or None,
            )
            st.success(
                f"Indexed frame `{out['event'].frame_id}` | Event `{out['event'].event_id}` | "
                f"Alerts triggered: {len(out['alerts'])}"
            )


def render_telemetry(orch: SecurityOrchestrator) -> None:
    st.header("Drone Telemetry")
    tel = list(reversed(orch.db.get_telemetry(limit=200)))
    if not tel:
        st.info("No telemetry recorded yet. Run a patrol sweep or scenario.")
        return

    df = pd.DataFrame(tel)
    latest = tel[-1]
    m1, m2, m3 = st.columns(3)
    m1.metric("Drone ID", latest["drone_id"])
    m2.metric("Current Zone", latest["location"])
    m3.metric("Battery", f"{latest['battery_pct']}%")
    m4, m5, m6 = st.columns(3)
    m4.metric("Altitude", f"{latest['altitude_m']} m")
    m5.metric("Speed", f"{latest['speed_mps']} m/s")
    m6.metric("Status", latest["status"])

    c1, c2 = st.columns(2)
    with c1:
        fig_bat = px.line(df, x="timestamp", y="battery_pct", markers=True, title="Battery Level (%) Over Time", template="plotly_dark")
        st.plotly_chart(fig_bat, use_container_width=True)
    with c2:
        fig_alt = px.line(df, x="timestamp", y=["altitude_m", "speed_mps"], markers=True, title="Altitude (m) & Speed (m/s)", template="plotly_dark")
        st.plotly_chart(fig_alt, use_container_width=True)

    st.dataframe(df.iloc[::-1], use_container_width=True, hide_index=True)


def render_video_analysis(orch: SecurityOrchestrator) -> None:
    st.header("Video Frames & Object Analysis (Modular VLM)")

    with st.expander("Why BLIP Was Selected Over CLIP (Architecture Note)", expanded=False):
        st.info(VLM_SELECTION_RATIONALE)

    col_mode1, col_mode2 = st.columns([2, 1])
    with col_mode1:
        use_real = st.toggle(
            f"Enable Optional Real BLIP VLM Mode ({BLIP_MODEL_ID})",
            value=orch.vlm.is_real_model,
            help="When OFF, runs fast deterministic SimulatedVLMAnalyzer. Real BLIP requires local/downloaded Hugging Face weights.",
        )
        allow_dl = st.checkbox("Allow downloading BLIP weights from Hugging Face if not cached (~990 MB)", value=False)
        if use_real != orch.vlm.is_real_model:
            orch.set_vlm_mode(use_real_vlm=use_real, allow_download=allow_dl)
    with col_mode2:
        st.metric("Active VLM Backend", "Real BLIP" if orch.vlm.is_real_model else "Simulated Demo VLM")

    frames = orch.db.get_frames(limit=50)
    if not frames:
        st.info("No video frames recorded yet.")
        return

    # Bonus enhancement: 1-sentence video summary
    summary_json = json.loads(orch.agent.tools["generate_incident_summary"].invoke({}))
    st.success(f"**1-Sentence Video Feed Summary:** {summary_json['one_sentence_summary']}")

    for fr in frames[:12]:
        source_badge = "REAL BLIP MODEL" if fr.get("is_real_model") else "SIMULATED VLM"
        with st.container(border=True):
            c_img, c_txt = st.columns([1, 2])
            with c_img:
                img_path = fr.get("image_path")
                if img_path and Path(img_path).exists():
                    st.image(img_path, caption=f"{fr['frame_id']} [{source_badge}]", use_container_width=True)
                else:
                    st.caption("No synthetic frame image saved for this batch record.")
            with c_txt:
                st.markdown(f"**Frame `{fr['frame_id']}`** — `{source_badge}` (`source={fr['source']}`)")
                st.write(f"**Timestamp:** `{fr['timestamp']}` | **Location:** `{fr['location']}`")
                st.write(f"**Description:** {fr['description']}")
                st.write(f"**Objects Detected:** `{', '.join(fr['objects_detected']) or 'None'}`")


def render_indexing_search(orch: SecurityOrchestrator) -> None:
    st.header("Event History & Frame-by-Frame Indexing")

    p1, p2, p3, p4 = st.columns(4)
    preset_query = None
    preset_loc = None
    if p1.button("Show all blue truck events", use_container_width=True):
        preset_query = "blue truck"
    if p2.button("Show all person events", use_container_width=True):
        preset_query = "person"
    if p3.button("Show Main Gate events", use_container_width=True):
        preset_loc = "Main Gate"
    if p4.button("Show Restricted Zone events", use_container_width=True):
        preset_loc = "Restricted"

    f1, f2, f3, f4 = st.columns(4)
    obj_q = f1.text_input("Object / Keyword Search", value=preset_query or "")
    loc_q = f2.text_input("Location Filter", value=preset_loc or "")
    act_q = f3.text_input("Activity / Event Type", value="")
    time_start = f4.text_input("Start Timestamp (ISO, optional)", value="")

    frames = orch.indexer.search_frames(
        object_query=obj_q or None,
        location=loc_q or None,
        start_time=time_start or None,
        limit=200,
    )
    events = orch.indexer.search_events(
        object_query=obj_q or None,
        location=loc_q or None,
        activity=act_q or None,
        start_time=time_start or None,
        limit=200,
    )

    t_ev, t_fr = st.tabs([f"Structured Security Events ({len(events)})", f"Indexed Video Frames ({len(frames)})"])
    with t_ev:
        if events:
            st.dataframe(pd.DataFrame(events), use_container_width=True, hide_index=True)
        else:
            st.info("No matching events.")
    with t_fr:
        if frames:
            st.dataframe(pd.DataFrame(frames), use_container_width=True, hide_index=True)
        else:
            st.info("No matching indexed frames.")


def render_alerts(orch: SecurityOrchestrator) -> None:
    st.header("Security Alerts & Configurable Rules")

    col_f1, col_f2 = st.columns(2)
    sev_filter = col_f1.selectbox("Filter by Severity", ["ALL", "CRITICAL", "HIGH", "MEDIUM", "LOW"])
    only_unack = col_f2.checkbox("Show unacknowledged alerts only", value=False)

    alerts = orch.db.get_alerts(
        severity=None if sev_filter == "ALL" else sev_filter,
        only_unacknowledged=only_unack,
        limit=200,
    )

    if alerts:
        df_alerts = pd.DataFrame(alerts)
        sev_counts = df_alerts["severity"].value_counts().reset_index()
        sev_counts.columns = ["severity", "count"]
        fig = px.bar(
            sev_counts,
            x="severity",
            y="count",
            color="severity",
            title="Alerts by Severity",
            template="plotly_dark",
            color_discrete_map={"CRITICAL": "#ef4444", "HIGH": "#f97316", "MEDIUM": "#eab308", "LOW": "#22c55e"},
        )
        st.plotly_chart(fig, use_container_width=True)

        for al in alerts:
            with st.container(border=True):
                c1, c2 = st.columns([4, 1.4])
                c1.markdown(f"**[{al['severity']}] `{al['alert_id']}`** — `{al['rule_name']}` @ **{al['location']}** (`{al['timestamp']}`)")
                c1.write(al["event_details"])
                c1.caption(f"Recommended Action: {al['recommended_action']}")
                if al["acknowledged"]:
                    c2.success("Acknowledged")
                else:
                    if c2.button("Acknowledge", key=f"ack_{al['alert_id']}"):
                        orch.db.acknowledge_alert(al["alert_id"])
                        st.rerun()
    else:
        st.info("No security alerts match the selected filter.")


def render_cctv_and_dispatch(orch: SecurityOrchestrator) -> None:
    st.header("CCTV Camera Monitoring, Parallel Investigation & Drone Dispatch")

    st.subheader("1. CCTV Camera Network (6 Property Cameras)")
    cams = orch.cctv.list_cameras()
    cols = st.columns(3)
    for idx, cam in enumerate(cams):
        with cols[idx % 3]:
            with st.container(border=True):
                status_icon = "🔴 ALERT" if cam.status == "ALERT" else "🟢 ONLINE"
                zone_tag = "RESTRICTED ZONE" if cam.is_restricted_zone else "Standard Zone"
                st.markdown(f"**{cam.name}**")
                st.write(f"Status: **{status_icon}** | `{zone_tag}`")
                st.caption(f"Location: {cam.location} | Coords: ({cam.x}, {cam.y})")
                if st.button(f"Trigger Suspicious Detection ({cam.camera_id})", key=f"trig_{cam.camera_id}"):
                    det_type = "restricted_entry" if cam.is_restricted_zone else "suspicious_activity"
                    res = orch.incident_manager.handle_detection(
                        camera_id=cam.camera_id,
                        detection_type=det_type,
                        description=f"Live simulated detection triggered on {cam.name}",
                        timestamp=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                    )
                    orch.dispatcher.dispatch_for_incident(res["incident"])
                    st.success(f"Parallel analysis + drone dispatch executed in {res['parallel_wall_ms']} ms!")
                    st.rerun()

    st.subheader("2. Parallel Investigation Status (Concurrent CCTV Analysis & Drone Prep)")
    incidents = orch.db.get_cctv_incidents(limit=30)
    if incidents:
        df_inc = pd.DataFrame(incidents)[
            [
                "incident_id",
                "camera_id",
                "monitored_zone",
                "priority_score",
                "severity",
                "status",
                "dispatch_decision",
                "cctv_analysis_started_at",
                "cctv_analysis_finished_at",
                "drone_prep_started_at",
                "drone_prep_finished_at",
            ]
        ]
        st.dataframe(df_inc, use_container_width=True, hide_index=True)

        latest_inc = incidents[0]
        if latest_inc.get("cctv_analysis_started_at") and latest_inc.get("drone_prep_started_at"):
            gantt_df = pd.DataFrame(
                [
                    {
                        "Task": "CCTV Footage Analysis",
                        "Start": latest_inc["cctv_analysis_started_at"],
                        "Finish": latest_inc["cctv_analysis_finished_at"],
                    },
                    {
                        "Task": "Drone Dispatch Readiness Prep",
                        "Start": latest_inc["drone_prep_started_at"],
                        "Finish": latest_inc["drone_prep_finished_at"],
                    },
                ]
            )
            fig_gantt = px.timeline(
                gantt_df,
                x_start="Start",
                x_end="Finish",
                y="Task",
                color="Task",
                title=f"Concurrent Timeline ({latest_inc['incident_id']})",
                template="plotly_dark",
            )
            st.plotly_chart(fig_gantt, use_container_width=True)
    else:
        st.info("No CCTV incidents recorded yet.")

    st.subheader("3. Drone Dispatch Simulation Missions")
    missions = orch.db.get_missions(limit=30)
    if missions:
        st.dataframe(pd.DataFrame(missions), use_container_width=True, hide_index=True)
    else:
        st.info("No drone dispatch missions yet.")


def render_tracking_history(orch: SecurityOrchestrator) -> None:
    st.header("Object Tracking & Investigation History")

    reports = orch.db.get_investigation_reports(limit=30)
    points = orch.db.get_tracking_history(limit=200)

    if reports:
        st.subheader("Investigation Reports")
        for rep in reports:
            badge = "⚠️" if rep["outcome"] == "TARGET_LOST_SEARCH_TERMINATED" else "✅"
            with st.expander(f"{badge} `{rep['report_id']}` | Target: `{rep['tracking_id']}` | {rep['outcome']}", expanded=True):
                st.write(rep["summary"])
                st.write(
                    f"**Last Known Position:** `({rep['last_known_x']}, {rep['last_known_y']})` in **{rep['last_known_location']}** | "
                    f"**Security Notified:** `{bool(rep['security_notified'])}`"
                )
    else:
        st.info("No investigation reports yet. Run Scenario 7 or Scenario 8.")

    if points:
        st.subheader("Simulated Movement & Search Path")
        df_pts = pd.DataFrame(points)
        fig = px.scatter(
            df_pts,
            x="x",
            y="y",
            color="status",
            symbol="tracking_id",
            hover_data=["timestamp", "location", "notes"],
            title="Bounded Property Tracking & Lost-Target Search Coordinates",
            template="plotly_dark",
        )
        fig.update_xaxes(range=[0, 1000])
        fig.update_yaxes(range=[0, 1000])
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(df_pts, use_container_width=True, hide_index=True)


def render_chatbot(orch: SecurityOrchestrator) -> None:
    st.header("AI Security Analyst Agent (LangChain)")
    st.caption(
        "Ask questions grounded in SQLite historical events, indexed frames, alerts, and drone missions. "
        "Runs offline via LangChain tools by default, or uses OPENAI/ANTHROPIC/GOOGLE_API_KEY if configured."
    )

    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []

    suggestions = [
        "What happened near the main gate today?",
        "How many times did the blue truck enter?",
        "Show restricted-area incidents.",
        "Which vehicles visited today?",
        "Summarize today's security events.",
        "What objects were in the video?",
    ]
    s_cols = st.columns(2)
    for idx, q in enumerate(suggestions):
        if s_cols[idx % 2].button(q, key=f"sug_{idx}", use_container_width=True):
            st.session_state.pending_question = q

    for msg in st.session_state.chat_messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("meta"):
                st.caption(msg["meta"])

    user_input = st.chat_input("Ask the Security Analyst Agent...") or st.session_state.pop("pending_question", None)
    if user_input:
        st.session_state.chat_messages.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)

        resp = orch.agent.ask(user_input)
        meta = f"Mode: `{resp.mode}` | Tools used: `{', '.join(resp.tools_used)}` | Evidence records: `{resp.evidence_count}`"
        st.session_state.chat_messages.append({"role": "assistant", "content": resp.answer, "meta": meta})
        with st.chat_message("assistant"):
            st.markdown(resp.answer)
            st.caption(meta)


def render_daily_summary(orch: SecurityOrchestrator) -> None:
    st.header("Daily Security Summary & Scalability Benchmark")

    summary_data = json.loads(orch.agent.tools["generate_incident_summary"].invoke({}))
    st.success(f"**1-Sentence Daily Summary:** {summary_data['one_sentence_summary']}")

    c1, c2 = st.columns(2)
    c1.metric("Total Events", summary_data["total_events"])
    c2.metric("Vehicle Sightings", summary_data["vehicle_events"])
    c3, c4 = st.columns(2)
    c3.metric("Person Detections", summary_data["person_events"])
    c4.metric("High/Critical Alerts", summary_data["high_or_critical_alerts"])

    st.subheader("SQLite Frame Indexing Scalability Benchmark")
    bench_size = st.slider("Number of simulated frames to index", min_value=500, max_value=10000, value=5000, step=500)
    if st.button("Run Scalability Benchmark"):
        with st.spinner(f"Indexing {bench_size} simulated frames into isolated SQLite + FTS5..."):
            with tempfile.TemporaryDirectory() as tmp_dir:
                bench_orch = SecurityOrchestrator(
                    db_path=Path(tmp_dir) / "scale_benchmark.db",
                    use_real_vlm=False,
                    render_images=False,
                )
                bench = bench_orch.run_scale_benchmark(num_frames=bench_size)
        st.success("Benchmark completed!")
        b1, b2, b3 = st.columns(3)
        b1.metric("Batch Insert Time", f"{bench['batch_insert_ms']} ms", delta=f"{bench['frames_indexed']} frames")
        b2.metric("FTS 'blue truck' Query", f"{bench['blue_truck_query_ms']} ms", delta=f"{bench['blue_truck_matches']} matches")
        b3.metric("Time + Location Query", f"{bench['time_location_query_ms']} ms", delta=f"{bench['time_location_matches']} matches")
        st.json(bench)


def main() -> None:
    orch = get_orchestrator()

    with st.sidebar:
        st.title("FlytBase Security AI")
        st.caption("Drone Security Analyst Agent")
        page = st.radio(
            "Operations Navigation",
            [
                "Overview Dashboard",
                "Live Monitoring Simulation",
                "Drone Telemetry",
                "Video Frames & Object Analysis",
                "Event History & Frame Indexing",
                "Security Alerts",
                "CCTV & Parallel Dispatch",
                "Object Tracking & Reports",
                "AI Security Analyst Chatbot",
                "Daily Security Summary",
            ],
        )
        st.divider()
        counts = orch.db.get_counts()
        st.write(f"**Frames:** {counts['frames']} | **Events:** {counts['events']}")
        st.write(f"**Alerts:** {counts['alerts']} ({counts['critical_alerts']} critical)")
        llm_status = (
            "Cloud LLM Configured"
            if any(os.getenv(k) for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY"))
            else "Offline LangChain Tools"
        )
        st.caption(f"Agent Mode: {llm_status}")

    if page == "Overview Dashboard":
        render_overview(orch)
    elif page == "Live Monitoring Simulation":
        render_live_simulation(orch)
    elif page == "Drone Telemetry":
        render_telemetry(orch)
    elif page == "Video Frames & Object Analysis":
        render_video_analysis(orch)
    elif page == "Event History & Frame Indexing":
        render_indexing_search(orch)
    elif page == "Security Alerts":
        render_alerts(orch)
    elif page == "CCTV & Parallel Dispatch":
        render_cctv_and_dispatch(orch)
    elif page == "Object Tracking & Reports":
        render_tracking_history(orch)
    elif page == "AI Security Analyst Chatbot":
        render_chatbot(orch)
    elif page == "Daily Security Summary":
        render_daily_summary(orch)


if __name__ == "__main__":
    main()
