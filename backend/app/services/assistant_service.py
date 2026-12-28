"""Orchestration service for MedCoord AI Doctor Assistant.

Pipeline:
  User question
    -> medical safety guardrail
    -> intent classification & controlled SQLAlchemy tools (RBAC enforced)
    -> optional OpenAI LLM summarization of verified results ONLY
    -> transparent fallback formatter when LLM is unavailable/unconfigured
"""

from datetime import datetime, timezone
import re
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import PriorityLevel
from app.models.user import User
from app.schemas.assistant import (
    AssistantChatRequest,
    AssistantMetricChip,
    AssistantResponse,
    AssistantStatusResponse,
)
from app.services.assistant_llm import LLMUnavailableError, generate_llm_response
from app.services.assistant_suggestions import get_contextual_suggestions
from app.services.assistant_tools import (
    log_assistant_audit,
    tool_get_bed_availability,
    tool_get_encounter_counts,
    tool_get_equipment_availability,
    tool_get_pending_transfers,
    tool_get_priority_distribution,
    tool_get_staff_availability,
    tool_get_waiting_cases,
    tool_search_patients,
)

CODE_PATTERN = re.compile(r"\b(?:PAT|ENC|ER|SYN)-[A-Z0-9-]+\b", re.IGNORECASE)

UNSAFE_MEDICAL_PATTERN = re.compile(
    r"\b(diagnos(e|is|ing)|prescrib(e|ed|ing)|medication|medicine|dosage|drug\b|"
    r"treatment plan|what treatment|should i give|cure\b|assign triage|"
    r"assign priority|decide priority|discharge this patient|delete patient|"
    r"release bed|allocate bed for me)\b",
    re.IGNORECASE,
)

DEPT_ALIASES: dict[str, str] = {
    "icu": "ICU",
    "intensive care": "ICU",
    "ed": "ED",
    "emergency dept": "ED",
    "trauma": "Trauma",
    "cardiac": "Cardiac",
    "ccu": "CCU",
    "pediatric": "Pediatric",
    "observation": "Observation",
}


def get_assistant_status() -> AssistantStatusResponse:
    """Return safe, non-secret assistant status metadata."""
    settings = get_settings()
    if not settings.ai_assistant_enabled:
        return AssistantStatusResponse(
            enabled=False,
            mode="disabled",
            provider="none",
            model=None,
        )
    if settings.is_llm_configured:
        return AssistantStatusResponse(
            enabled=True,
            mode="llm",
            provider="openai",
            model=settings.openai_model,
        )
    return AssistantStatusResponse(
        enabled=True,
        mode="fallback",
        provider="rule-based-fallback",
        model=None,
    )


def _extract_department_hint(text: str) -> str | None:
    lower = text.lower()
    for alias, normalized in DEPT_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", lower):
            return normalized
    return None


def _guidance_answer(lower: str) -> str | None:
    if any(k in lower for k in ("how do i register", "how to register", "mandatory", "required field")):
        return (
            "To register a patient, open **Emergency Intake** from the left menu and complete:\n"
            "1. **Patient Information:** Full Name, Age, Gender, Mobile Number (exactly 10 digits), and Address.\n"
            "2. **Emergency Details:** Optional reason for visit/symptoms and current status.\n"
            "3. **Department Assignment:** Select the receiving hospital department.\n"
            "4. **Triage Assessment:** Authorized medical staff must manually select a triage priority (P1–P4).\n"
            "Once saved, the patient receives a Patient ID and Encounter ID and appears in **Recently Registered Patients** and **Patient Queue**."
        )
    if any(k in lower for k in ("explain triage", "p1 priority", "priority categor", "triage level")):
        return (
            "Triage priority categories used in MedCoord:\n"
            "- **P1 — Immediate (Life-Threatening):** Needs immediate resuscitation and clinical attention.\n"
            "- **P2 — Emergency (Very Urgent):** Target assessment within 10 minutes.\n"
            "- **P3 — Urgent (Needs Prompt Care):** Target assessment within 30 minutes.\n"
            "- **P4 — Less Urgent (Standard Care):** Target assessment within 60 minutes.\n"
            "Note: Triage priority must always be assigned manually by qualified medical staff."
        )
    if "encounter status" in lower:
        return (
            "Encounter status definitions:\n"
            "- **Incoming EMS / Arriving by Ambulance:** En route pre-arrival notice.\n"
            "- **Triaged / Assessed:** Initial triage completed and waiting to be seen.\n"
            "- **Awaiting Bed / Waiting for Bed:** Assessed and waiting for an assigned ward bed.\n"
            "- **In Treatment:** Actively receiving clinical care.\n"
            "- **Discharged / Transferred:** Completed visit or moved to another unit."
        )
    if "transfer status" in lower:
        return (
            "Patient transfer statuses:\n"
            "- **Pending:** Request submitted and waiting for coordination or receiving bed confirmation.\n"
            "- **In Transit:** Patient transport is currently underway.\n"
            "- **Completed:** Patient received by the destination unit.\n"
            "- **Cancelled:** Transfer request was withdrawn or no longer required."
        )
    if "find a patient by id" in lower:
        return (
            "You can find a patient by typing their **Patient ID** (e.g., `PAT-...`), **Encounter ID** (`ENC-...`), "
            "or **name** either directly into this chat (for example: *Find patient PAT-20261222-3151*) "
            "or into the **global search bar** at the top of the screen."
        )
    return None


def _build_fallback_answer(
    *,
    question: str,
    verified_data: dict[str, Any],
    tools_used: list[str],
) -> tuple[str, list[AssistantMetricChip], list[dict[str, Any]]]:
    """Build a crisp, accurate answer strictly from verified SQLAlchemy results."""
    parts: list[str] = []
    metrics: list[AssistantMetricChip] = []
    records: list[dict[str, Any]] = []
    lower = question.lower()

    if "search_patients" in verified_data:
        res = verified_data["search_patients"]
        count = res["count"]
        if count == 0:
            parts.append(
                f"No matching patient, encounter, or case record was found for **\"{res['query']}\"** in PostgreSQL."
            )
        else:
            lines = [f"Found **{count}** matching record(s) for **\"{res['query']}\"** in PostgreSQL:"]
            for m in res["matches"][:5]:
                prio = f" · {m['priority']}" if m.get("priority") else ""
                stat = f" · {m['status']}" if m.get("status") else ""
                lines.append(f"- **{m['name']}** (`{m['code']}`){prio} — {m['department']}{stat}")
            parts.append("\n".join(lines))
            metrics.append(AssistantMetricChip(label="Matches", value=str(count), tone="teal"))
            records.extend(res["matches"])

    if "waiting_cases" in verified_data:
        w = verified_data["waiting_cases"]
        avg_text = f" (average wait: **{w['avg_wait_minutes']} min**)" if w["avg_wait_minutes"] is not None else ""
        parts.append(f"There are currently **{w['waiting_count']}** waiting emergency case(s){avg_text}.")
        metrics.append(AssistantMetricChip(label="Waiting Cases", value=str(w["waiting_count"]), tone="amber"))
        if w["avg_wait_minutes"] is not None:
            metrics.append(AssistantMetricChip(label="Avg Wait", value=f"{w['avg_wait_minutes']}m", tone="blue"))
        records.extend(w.get("records", []))

    if "encounter_counts" in verified_data:
        ec = verified_data["encounter_counts"]
        if "p1" in lower or "p2" in lower:
            parts.append(
                f"There are **{ec['matched_priority_count']}** active P1/P2 high-priority case(s) "
                f"out of **{ec['active_encounters']}** active encounter(s)."
            )
            metrics.append(
                AssistantMetricChip(label="P1/P2 Active", value=str(ec["matched_priority_count"]), tone="red")
            )
        else:
            parts.append(
                f"Currently **{ec['active_encounters']}** active encounter(s) "
                f"(**{ec['total_encounters']}** total recorded in PostgreSQL)."
            )
        metrics.append(AssistantMetricChip(label="Active Cases", value=str(ec["active_encounters"]), tone="teal"))
        records.extend(ec.get("records", []))

    if "priority_distribution" in verified_data:
        pd = verified_data["priority_distribution"]
        if pd["total_active"] == 0:
            parts.append("There are currently **0** active encounters to show in priority distribution.")
        else:
            lines = [f"Current priority distribution across **{pd['total_active']}** active encounter(s):"]
            for tier in pd["distribution"]:
                lines.append(f"- **{tier['level']} ({tier['label']}):** {tier['count']} ({tier['percentage']}%)")
            parts.append("\n".join(lines))
        metrics.append(AssistantMetricChip(label="Active Total", value=str(pd["total_active"]), tone="navy"))

    if "bed_availability" in verified_data:
        ba = verified_data["bed_availability"]
        if ba["department_count"] == 0:
            parts.append("No matching department bed records are currently stored in PostgreSQL.")
        else:
            lines = [
                f"Total available beds across **{ba['department_count']}** matching department(s): "
                f"**{ba['available_beds']}** of **{ba['total_beds']}**."
            ]
            if ba["most_available_department"] and "most available" in lower:
                m = ba["most_available_department"]
                lines.append(
                    f"Most available: **{m['department']}** (**{m['available']}** open beds)."
                )
            elif ba["highest_occupancy_department"] and "highest occupancy" in lower:
                h = ba["highest_occupancy_department"]
                lines.append(
                    f"Highest occupancy: **{h['department']}** (**{h['occupancy_pct']}%**, {h['available']} open)."
                )
            for dept in ba["departments"][:6]:
                lines.append(
                    f"- **{dept['department']}:** {dept['available']} available ({dept['occupied']}/{dept['total']} occupied, {dept['occupancy_pct']}%)"
                )
            parts.append("\n".join(lines))
            metrics.append(
                AssistantMetricChip(
                    label="Available Beds",
                    value=f"{ba['available_beds']}/{ba['total_beds']}",
                    tone="blue",
                )
            )

    if "equipment_availability" in verified_data:
        eq = verified_data["equipment_availability"]
        if eq["item_count"] == 0:
            parts.append("No equipment inventory records are currently stored in PostgreSQL.")
        else:
            lines = [
                f"**{eq['total_available']}** unit(s) currently ready across **{eq['item_count']}** equipment categories "
                f"(**{eq['shortage_count']}** low-reserve/shortage alert(s))."
            ]
            target_list = eq["shortages"] if "shortage" in lower and eq["shortages"] else eq["items"]
            for item in target_list[:6]:
                flag = " ⚠️ Low reserve" if item["low_reserve"] else ""
                lines.append(
                    f"- **{item['name']}:** {item['available']} ready, {item['in_use']} in use, {item['maintenance']} in service{flag}"
                )
            parts.append("\n".join(lines))
            metrics.append(
                AssistantMetricChip(label="Ready Units", value=str(eq["total_available"]), tone="teal")
            )
            if eq["shortage_count"] > 0:
                metrics.append(
                    AssistantMetricChip(label="Low Reserve", value=str(eq["shortage_count"]), tone="amber")
                )

    if "staff_availability" in verified_data:
        st = verified_data["staff_availability"]
        if st["group_count"] == 0:
            parts.append("No staff availability records are currently stored in PostgreSQL.")
        else:
            lines = [f"**{st['total_on_duty']}** of **{st['total_roster']}** clinicians currently on duty:"]
            for g in st["groups"][:6]:
                lines.append(f"- **{g['role']} ({g['unit']}):** {g['on_duty']}/{g['total']} on duty ({g['on_break']} on break)")
            parts.append("\n".join(lines))
            metrics.append(
                AssistantMetricChip(
                    label="On Duty",
                    value=f"{st['total_on_duty']}/{st['total_roster']}",
                    tone="teal",
                )
            )

    if "pending_transfers" in verified_data:
        tr = verified_data["pending_transfers"]
        if tr["pending_count"] == 0:
            parts.append("There are currently **0** pending patient transfers in PostgreSQL.")
        else:
            lines = [
                f"There are **{tr['pending_count']}** pending transfer(s) "
                f"(**{tr['incoming_count']}** incoming, **{tr['outgoing_count']}** outgoing):"
            ]
            for item in tr["transfers"][:5]:
                lines.append(
                    f"- `{item['code']}` ({item['priority']}, {item['direction']}): {item['from_unit']} → {item['to_unit']}"
                )
            parts.append("\n".join(lines))
        metrics.append(AssistantMetricChip(label="Pending Transfers", value=str(tr["pending_count"]), tone="navy"))

    if not parts:
        parts.append(
            "I can help with live operational queries — try asking about **waiting cases**, **available beds**, "
            "**priority distribution**, **equipment**, **staff**, **pending transfers**, or **finding a patient by ID** "
            "(for example: `Find patient PAT-20261222-3151`)."
        )

    return "\n\n".join(parts), metrics, records[:6]


def handle_assistant_chat(
    db: Session,
    user: User,
    payload: AssistantChatRequest,
) -> AssistantResponse:
    """Process an authenticated assistant chat turn safely."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    suggestions = get_contextual_suggestions(payload.page_context)

    if not settings.ai_assistant_enabled:
        return AssistantResponse(
            answer="The AI Doctor Assistant is currently disabled by administrator configuration.",
            mode="disabled",
            provider="none",
            source="Safety policy",
            retrieved_at=now,
            suggestions=suggestions,
        )

    question = payload.message.strip()
    lower = question.lower()

    # 1. Medical & operational mutation safety guardrails
    if UNSAFE_MEDICAL_PATTERN.search(question):
        return AssistantResponse(
            answer=(
                "I am a **hospital operations assistant** and cannot diagnose patients, prescribe medications, "
                "recommend treatments, assign triage priorities, or automatically modify patient/bed records. "
                "All clinical assessments and resource changes must be performed by qualified, authorized staff."
            ),
            mode="llm" if settings.is_llm_configured else "fallback",
            provider="openai" if settings.is_llm_configured else "rule-based-fallback",
            model=settings.openai_model if settings.is_llm_configured else None,
            source="Safety policy",
            retrieved_at=now,
            suggestions=suggestions,
            medical_safety_note="Clinical decisions require qualified medical professionals.",
        )

    # 2. Pure operational how-to guidance (no DB query required)
    guidance = _guidance_answer(lower)
    if guidance is not None and not CODE_PATTERN.search(question):
        return AssistantResponse(
            answer=guidance,
            mode="llm" if settings.is_llm_configured else "fallback",
            provider="openai" if settings.is_llm_configured else "rule-based-fallback",
            model=settings.openai_model if settings.is_llm_configured else None,
            source="Operational guidance",
            retrieved_at=now,
            suggestions=suggestions,
        )

    # 3. Intent classification -> controlled read-only SQLAlchemy tools
    verified_data: dict[str, Any] = {}
    tools_used: list[str] = []

    try:
        code_match = CODE_PATTERN.search(question)
        if code_match:
            tools_used.append("search_patients")
            verified_data["search_patients"] = tool_search_patients(
                db, user, query=code_match.group(0)
            )
        elif re.search(r"\b(find|search|lookup|look up|patient)\b", lower) and not any(
            k in lower for k in ("waiting", "transfer", "how do i", "register")
        ):
            cleaned_query = re.sub(
                r"\b(find|search|lookup|look up|for|patient|record|show|me)\b",
                "",
                question,
                flags=re.IGNORECASE,
            ).strip(" ?.!")
            if cleaned_query:
                tools_used.append("search_patients")
                verified_data["search_patients"] = tool_search_patients(
                    db, user, query=cleaned_query
                )

        if "waiting" in lower:
            tools_used.append("get_waiting_cases")
            verified_data["waiting_cases"] = tool_get_waiting_cases(db, user)

        if any(k in lower for k in ("p1", "p2", "active case", "emergency case", "how many encounter")):
            priorities = (
                [PriorityLevel.P1, PriorityLevel.P2]
                if ("p1" in lower or "p2" in lower)
                else None
            )
            tools_used.append("get_encounter_counts")
            verified_data["encounter_counts"] = tool_get_encounter_counts(
                db, user, priorities=priorities
            )

        if "priority" in lower and "distribution" in lower:
            tools_used.append("get_priority_distribution")
            verified_data["priority_distribution"] = tool_get_priority_distribution(db, user)
        elif "priority" in lower and "p1" not in lower and "p2" not in lower:
            tools_used.append("get_priority_distribution")
            verified_data["priority_distribution"] = tool_get_priority_distribution(db, user)

        if any(k in lower for k in ("bed", "occupancy", "ward", "icu")):
            dept_hint = _extract_department_hint(question)
            tools_used.append("get_bed_availability")
            verified_data["bed_availability"] = tool_get_bed_availability(
                db, user, department_filter=dept_hint
            )

        if any(k in lower for k in ("equipment", "ventilator", "monitor", "defibrillator", "shortage")):
            tools_used.append("get_equipment_availability")
            verified_data["equipment_availability"] = tool_get_equipment_availability(db, user)

        if any(k in lower for k in ("staff", "on-duty", "on duty", "nurse", "doctor", "roster")):
            tools_used.append("get_staff_availability")
            verified_data["staff_availability"] = tool_get_staff_availability(db, user)

        if "transfer" in lower:
            tools_used.append("get_pending_transfers")
            verified_data["pending_transfers"] = tool_get_pending_transfers(db, user)
    except HTTPException as exc:
        return AssistantResponse(
            answer=exc.detail if isinstance(exc.detail, str) else "Access denied.",
            mode="fallback",
            provider="rule-based-fallback",
            source="Safety policy",
            retrieved_at=now,
            suggestions=suggestions,
        )

    # Audit log for executed operational queries (non-PII summaries only)
    log_assistant_audit(db, user, tools_used)

    fallback_answer, metrics, records = _build_fallback_answer(
        question=question,
        verified_data=verified_data,
        tools_used=tools_used,
    )

    source_label = "Live PostgreSQL data" if tools_used else "Operational guidance"

    # 4. Call OpenAI LLM when configured; transparently fall back otherwise
    if settings.is_llm_configured:
        try:
            llm_answer, model_name = generate_llm_response(
                user_message=question,
                history=payload.history,
                verified_context={
                    "page_context": payload.page_context,
                    "retrieved_at": now.isoformat(),
                    "database_results": verified_data,
                },
            )
            return AssistantResponse(
                answer=llm_answer,
                mode="llm",
                provider="openai",
                model=model_name,
                source=source_label,
                retrieved_at=now,
                tools_used=tools_used,
                metrics=metrics,
                verified_records=records,
                suggestions=suggestions,
            )
        except LLMUnavailableError as exc:
            return AssistantResponse(
                answer=fallback_answer,
                mode="fallback",
                provider="rule-based-fallback",
                source=source_label,
                retrieved_at=now,
                tools_used=tools_used,
                metrics=metrics,
                verified_records=records,
                suggestions=suggestions,
                fallback_notice=(
                    f"LLM provider unavailable ({exc}). Showing database-backed fallback answer."
                ),
            )

    return AssistantResponse(
        answer=fallback_answer,
        mode="fallback",
        provider="rule-based-fallback",
        source=source_label,
        retrieved_at=now,
        tools_used=tools_used,
        metrics=metrics,
        verified_records=records,
        suggestions=suggestions,
        fallback_notice=(
            "Fallback mode active (OPENAI_API_KEY not configured). Answers are generated directly from live PostgreSQL queries."
        ),
    )
