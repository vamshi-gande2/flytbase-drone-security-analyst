"""LangChain-powered Security Analyst Agent with optional LLM and offline tool fallback."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from agent.tools import create_security_tools
from config import PROPERTY_ZONES
from database.db import SecurityDatabase


@dataclass
class AgentResponse:
    """Structured response returned by the Security Analyst Agent."""

    answer: str
    tools_used: List[str]
    mode: str
    evidence_count: int
    raw_records: List[Dict[str, Any]] = field(default_factory=list)


class SecurityAnalystAgent:
    """Conversational analyst that answers security queries using LangChain tools and historical context."""

    def __init__(self, db: SecurityDatabase, use_llm_if_available: bool = True) -> None:
        self.db = db
        self.tools = {t.name: t for t in create_security_tools(db)}
        self.use_llm_if_available = use_llm_if_available
        self.chat_history: List[Dict[str, str]] = []
        self.context_memory: Dict[str, Optional[str]] = {
            "last_object": None,
            "last_location": None,
            "last_topic": None,
        }

    def reset_context(self) -> None:
        self.chat_history.clear()
        self.context_memory = {
            "last_object": None,
            "last_location": None,
            "last_topic": None,
        }

    def _try_llm_agent(self, question: str) -> Optional[AgentResponse]:
        """Use a real LangChain chat model when an API key is configured via environment variables."""
        if not self.use_llm_if_available:
            return None

        llm = None
        provider_name = ""
        try:
            if os.getenv("OPENAI_API_KEY"):
                from langchain_openai import ChatOpenAI

                llm = ChatOpenAI(model=os.getenv("LLM_MODEL") or "gpt-4o-mini", temperature=0)
                provider_name = "openai"
            elif os.getenv("ANTHROPIC_API_KEY"):
                from langchain_anthropic import ChatAnthropic

                llm = ChatAnthropic(
                    model=os.getenv("LLM_MODEL") or "claude-3-5-sonnet-latest", temperature=0
                )
                provider_name = "anthropic"
            elif os.getenv("GOOGLE_API_KEY"):
                from langchain_google_genai import ChatGoogleGenerativeAI

                llm = ChatGoogleGenerativeAI(
                    model=os.getenv("LLM_MODEL") or "gemini-2.5-flash", temperature=0
                )
                provider_name = "google_genai"
        except Exception:
            llm = None

        if llm is None:
            return None

        try:
            from langchain.agents import create_agent

            history_text = "\n".join(
                f"{m['role'].upper()}: {m['content']}" for m in self.chat_history[-6:]
            )
            prompt_input = (
                "You are the FlytBase Drone Security Analyst Agent. Always call tools to ground your "
                "answers in actual SQLite telemetry, frames, events, alerts, and drone missions.\n"
                f"Recent conversation:\n{history_text}\n\nCurrent question: {question}"
            )
            graph = create_agent(llm, list(self.tools.values()))
            result = graph.invoke({"messages": [("user", prompt_input)]})
            messages = result.get("messages", [])
            final_text = ""
            tools_used: List[str] = []
            for msg in messages:
                if hasattr(msg, "tool_calls") and msg.tool_calls:
                    for tc in msg.tool_calls:
                        name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)
                        if name:
                            tools_used.append(name)
                if getattr(msg, "type", "") == "ai" and getattr(msg, "content", ""):
                    final_text = str(msg.content)

            if final_text:
                self._record_turn(question, final_text)
                return AgentResponse(
                    answer=final_text,
                    tools_used=list(dict.fromkeys(tools_used)) or ["langchain_llm"],
                    mode=f"llm_langchain_agent ({provider_name})",
                    evidence_count=len(tools_used),
                )
        except Exception:
            return None
        return None

    def _extract_location(self, q_lower: str) -> Optional[str]:
        for zone_name in PROPERTY_ZONES:
            if zone_name.lower() in q_lower:
                return zone_name
        if "gate" in q_lower:
            return "Main Gate"
        if "restricted" in q_lower and "warehouse" in q_lower:
            return "Restricted Warehouse Zone"
        if "warehouse" in q_lower:
            return "Warehouse"
        if "loading" in q_lower:
            return "Loading Bay"
        if "parking" in q_lower:
            return "Parking Lot"
        if "north" in q_lower:
            return "North Perimeter"
        if "south" in q_lower:
            return "South Fence"
        return None

    def _extract_object_query(self, q_lower: str) -> Optional[str]:
        known_phrases = [
            "blue ford f150",
            "blue ford",
            "ford f150",
            "blue truck",
            "ford pickup",
            "pickup truck",
            "blue pickup",
            "truck",
            "vehicle",
            "person",
            "people",
        ]
        for phrase in known_phrases:
            if phrase in q_lower:
                if phrase == "people":
                    return "person"
                return phrase
        return None

    def _record_turn(self, question: str, answer: str) -> None:
        self.chat_history.append({"role": "user", "content": question})
        self.chat_history.append({"role": "assistant", "content": answer})

    def ask(self, question: str) -> AgentResponse:
        """Answer a natural-language security question using LangChain tools and context memory."""
        llm_resp = self._try_llm_agent(question)
        if llm_resp is not None:
            return llm_resp

        q = question.strip()
        q_lower = q.lower()
        tools_used: List[str] = []

        location = self._extract_location(q_lower)
        obj_query = self._extract_object_query(q_lower)

        # Resolve conversational follow-up pronouns from prior turns
        is_followup = any(
            pron in q_lower
            for pron in ["it ", " it", "that ", "there", "those", "them", "same ", "follow-up", "again", "more details"]
        )
        if is_followup:
            if obj_query is None and self.context_memory["last_object"]:
                obj_query = self.context_memory["last_object"]
            if location is None and self.context_memory["last_location"]:
                location = self.context_memory["last_location"]

        if location:
            self.context_memory["last_location"] = location
        if obj_query:
            self.context_memory["last_object"] = obj_query

        # Route 1: Restricted-area incidents
        if "restricted" in q_lower:
            self.context_memory["last_topic"] = "restricted"
            res_events = json.loads(
                self.tools["search_historical_events"].invoke(
                    {"location": "Restricted", "limit": 50}
                )
            )
            res_alerts = json.loads(
                self.tools["check_security_alerts"].invoke({"severity": "CRITICAL", "limit": 50})
            )
            tools_used.extend(["search_historical_events", "check_security_alerts"])
            events = res_events["events"]
            alerts = [
                a for a in res_alerts["alerts"] if "restricted" in a["location"].lower() or "restricted" in a["event_details"].lower()
            ]
            if not events and not alerts:
                answer = "No restricted-area incidents have been recorded yet."
            else:
                lines = [
                    f"Found **{len(events)} restricted-area event(s)** and **{len(alerts)} critical restricted-area alert(s)**:"
                ]
                for ev in events[:8]:
                    lines.append(
                        f"- `{ev['timestamp']}` | **{ev['location']}** | `{ev['object_category']}` ({ev['activity']}) — {ev['description']}"
                    )
                for al in alerts[:5]:
                    lines.append(
                        f"- Alert `{al['alert_id']}` (**{al['severity']}**): {al['event_details']}"
                    )
                answer = "\n".join(lines)
            self._record_turn(question, answer)
            return AgentResponse(answer, tools_used, "local_langchain_tools", len(events) + len(alerts), events)

        # Route 2: Which vehicles visited today?
        if "which vehicle" in q_lower or "vehicles visited" in q_lower or "all vehicles" in q_lower:
            self.context_memory["last_object"] = "vehicle"
            res = json.loads(
                self.tools["search_historical_events"].invoke({"object_query": "vehicle", "limit": 100})
            )
            tools_used.append("search_historical_events")
            events = res["events"]
            if not events:
                answer = "No vehicle visits have been recorded in the event log yet."
            else:
                grouped: Dict[str, List[Dict[str, Any]]] = {}
                for ev in events:
                    attrs = ev.get("object_attributes", {})
                    label = " ".join(
                        part for part in [attrs.get("color", ""), attrs.get("make_model", "Vehicle")] if part
                    ).strip()
                    grouped.setdefault(label, []).append(ev)
                lines = [f"Recorded **{len(events)} vehicle event(s)** across **{len(grouped)} unique vehicle profile(s)**:"]
                for label, items in grouped.items():
                    times = ", ".join(f"`{i['timestamp']}` @ {i['location']}" for i in items)
                    lines.append(f"- **{label}** ({len(items)} sighting(s)): {times}")
                answer = "\n".join(lines)
            self._record_turn(question, answer)
            return AgentResponse(answer, tools_used, "local_langchain_tools", len(events), events)

        # Route 3: What objects were in the video / frames?
        if "what objects" in q_lower or "objects were in" in q_lower or "frames" in q_lower:
            res = json.loads(
                self.tools["retrieve_indexed_frames"].invoke(
                    {"object_query": obj_query, "location": location, "limit": 100}
                )
            )
            tools_used.append("retrieve_indexed_frames")
            frames = res["frames"]
            if not frames:
                answer = "No matching indexed video frames were found."
            else:
                object_counts: Dict[str, int] = {}
                for fr in frames:
                    for obj in fr.get("objects_detected", []):
                        object_counts[obj] = object_counts.get(obj, 0) + 1
                summary_items = ", ".join(f"**{k}** ({v})" for k, v in sorted(object_counts.items()))
                lines = [
                    f"Inspected **{len(frames)} indexed frame(s)**"
                    + (f" at **{location}**" if location else "")
                    + f": detected objects include {summary_items or 'no foreground objects'}."
                ]
                for fr in frames[:5]:
                    lines.append(f"- `{fr['frame_id']}` ({fr['timestamp']}, {fr['location']}): {fr['description']}")
                answer = "\n".join(lines)
            self._record_turn(question, answer)
            return AgentResponse(answer, tools_used, "local_langchain_tools", len(frames), frames)

        # Route 4: Summarize today's security events (and 1-sentence summary)
        if "summarize" in q_lower or "summary" in q_lower or "overview" in q_lower:
            res = json.loads(
                self.tools["generate_incident_summary"].invoke({"location": location})
            )
            inv = json.loads(self.tools["get_investigation_status"].invoke({"limit": 10}))
            tools_used.extend(["generate_incident_summary", "get_investigation_status"])
            lines = [
                f"**Executive Summary:** {res['one_sentence_summary']}",
                "",
                f"- **Total Events:** {res['total_events']} ({res['vehicle_events']} vehicle, {res['person_events']} person)",
                f"- **Security Alerts:** {res['total_alerts']} total ({res['high_or_critical_alerts']} high/critical)",
                f"- **Active Zones:** {', '.join(res['locations']) if res['locations'] else 'None'}",
                f"- **CCTV Incidents / Drone Missions:** {len(inv['cctv_incidents'])} CCTV incident(s), {len(inv['drone_missions'])} drone mission(s)",
            ]
            if res["sample_events"]:
                lines.append("\n**Key Timeline Highlights:**")
                for ev in res["sample_events"][:6]:
                    lines.append(f"- `{ev['timestamp']}` | {ev['location']} — {ev['description']}")
            answer = "\n".join(lines)
            self._record_turn(question, answer)
            return AgentResponse(answer, tools_used, "local_langchain_tools", res["total_events"], res["sample_events"])

        # Route 5: Drone / CCTV / Investigation / Tracking queries
        if any(w in q_lower for w in ["cctv", "dispatch", "mission", "tracking", "lost", "drone investigation"]):
            inv = json.loads(self.tools["get_investigation_status"].invoke({"limit": 20}))
            tools_used.append("get_investigation_status")
            incidents = inv["cctv_incidents"]
            missions = inv["drone_missions"]
            reports = inv["investigation_reports"]
            lines = [
                f"Found **{len(incidents)} CCTV incident(s)**, **{len(missions)} drone mission(s)**, and **{len(reports)} investigation report(s)**:"
            ]
            for inc in incidents[:5]:
                lines.append(
                    f"- **{inc['camera_name']}** ({inc['severity']}, priority `{inc['priority_score']}`): {inc['description']} -> `{inc['dispatch_decision']}`"
                )
            for rep in reports[:5]:
                lines.append(
                    f"- Report `{rep['report_id']}` for `{rep['tracking_id']}`: **{rep['outcome']}** at `{rep['last_known_location']}` ({rep['last_known_x']}, {rep['last_known_y']}). {rep['summary']}"
                )
            answer = "\n".join(lines)
            self._record_turn(question, answer)
            return AgentResponse(answer, tools_used, "local_langchain_tools", len(incidents) + len(reports), incidents)

        # Route 6: Alerts queries
        if "alert" in q_lower:
            sev = None
            for s in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]:
                if s.lower() in q_lower:
                    sev = s
                    break
            res = json.loads(self.tools["check_security_alerts"].invoke({"severity": sev, "limit": 30}))
            tools_used.append("check_security_alerts")
            alerts = res["alerts"]
            if not alerts:
                answer = "No matching security alerts found."
            else:
                lines = [f"Found **{len(alerts)} security alert(s)**:"]
                for al in alerts[:10]:
                    lines.append(f"- `{al['timestamp']}` | **{al['severity']}** | {al['location']} — {al['event_details']}")
                answer = "\n".join(lines)
            self._record_turn(question, answer)
            return AgentResponse(answer, tools_used, "local_langchain_tools", len(alerts), alerts)

        # Route 7: Count / "How many times..." or general object/location query
        is_count = "how many" in q_lower or "count" in q_lower
        activity_filter = "entering" if "enter" in q_lower else ("loitering" if "loiter" in q_lower else None)

        ev_res = json.loads(
            self.tools["search_historical_events"].invoke(
                {
                    "object_query": obj_query,
                    "location": location,
                    "activity": activity_filter if not is_count else None,
                    "limit": 100,
                }
            )
        )
        fr_res = json.loads(
            self.tools["retrieve_indexed_frames"].invoke(
                {"object_query": obj_query, "location": location, "limit": 50}
            )
        )
        tools_used.extend(["search_historical_events", "retrieve_indexed_frames"])
        events = ev_res["events"]
        frames = fr_res["frames"]

        if is_count:
            # If user asked "How many times did the blue truck enter?", count entering/sightings accurately
            filtered = [
                e for e in events if (activity_filter is None or e["activity"] == activity_filter or e["activity"] == "entering")
            ] or events
            target_label = obj_query or "matching object"
            if not filtered:
                answer = f"The {target_label} was recorded **0 times**."
            else:
                times = "; ".join(f"`{e['timestamp']}` at **{e['location']}** ({e['activity']})" for e in filtered)
                answer = f"The **{target_label}** appeared **{len(filtered)} time(s)**: {times}."
            self._record_turn(question, answer)
            return AgentResponse(answer, tools_used, "local_langchain_tools", len(filtered), filtered)

        if not events and not frames:
            answer = (
                "No historical events matched your query"
                + (f" for `{obj_query}`" if obj_query else "")
                + (f" near `{location}`" if location else "")
                + ". Try running one of the sample scenarios first."
            )
        else:
            header = f"Found **{len(events)} event(s)** and **{len(frames)} indexed frame(s)**"
            if location:
                header += f" near **{location}**"
            if obj_query:
                header += f" matching **{obj_query}**"
            lines = [header + ":"]
            for ev in events[:10]:
                lines.append(
                    f"- `{ev['timestamp']}` | **{ev['location']}** | `{ev['object_category']}` (`{ev['activity']}`) — {ev['description']}"
                )
            answer = "\n".join(lines)
        self._record_turn(question, answer)
        return AgentResponse(answer, tools_used, "local_langchain_tools", len(events), events)
