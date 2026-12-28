"""Contextual clickable suggestions for each authenticated application page."""

from app.schemas.assistant import AssistantSuggestion, PageContext

SUGGESTIONS_BY_PAGE: dict[PageContext, list[AssistantSuggestion]] = {
    "dashboard": [
        AssistantSuggestion(
            id="dash-waiting",
            label="Waiting emergency cases",
            prompt="How many emergency cases are waiting?",
        ),
        AssistantSuggestion(
            id="dash-beds",
            label="Available beds by department",
            prompt="Which departments have available beds?",
        ),
        AssistantSuggestion(
            id="dash-transfers",
            label="Pending patient transfers",
            prompt="Show pending patient transfers.",
        ),
        AssistantSuggestion(
            id="dash-equipment",
            label="Equipment availability",
            prompt="Check equipment availability.",
        ),
        AssistantSuggestion(
            id="dash-priority",
            label="Priority distribution",
            prompt="Show current priority distribution.",
        ),
    ],
    "emergency_intake": [
        AssistantSuggestion(
            id="intake-how",
            label="How to register a patient",
            prompt="How do I register a patient?",
        ),
        AssistantSuggestion(
            id="intake-fields",
            label="Mandatory intake fields",
            prompt="Which registration fields are mandatory?",
        ),
        AssistantSuggestion(
            id="intake-triage",
            label="Explain triage priorities",
            prompt="Explain triage priority categories.",
        ),
        AssistantSuggestion(
            id="intake-open-queue",
            label="Open Patient Queue",
            prompt="Open Patient Queue",
            action_type="navigate",
            target_route="/patient-queue",
        ),
    ],
    "patient_queue": [
        AssistantSuggestion(
            id="queue-find",
            label="Find a patient by ID",
            prompt="How can I find a patient by ID?",
        ),
        AssistantSuggestion(
            id="queue-waiting",
            label="Show waiting encounters",
            prompt="Show waiting encounters.",
        ),
        AssistantSuggestion(
            id="queue-p1p2",
            label="Show P1 and P2 cases",
            prompt="Show P1 and P2 cases.",
        ),
        AssistantSuggestion(
            id="queue-status",
            label="Explain encounter statuses",
            prompt="Explain encounter statuses.",
        ),
    ],
    "bed_management": [
        AssistantSuggestion(
            id="beds-available",
            label="Available beds",
            prompt="Which departments have available beds?",
        ),
        AssistantSuggestion(
            id="beds-occupancy",
            label="Show bed occupancy",
            prompt="Show bed occupancy.",
        ),
        AssistantSuggestion(
            id="beds-highest",
            label="Highest occupancy wards",
            prompt="Which departments have the highest occupancy?",
        ),
    ],
    "equipment_management": [
        AssistantSuggestion(
            id="equip-available",
            label="Available equipment",
            prompt="Show available equipment.",
        ),
        AssistantSuggestion(
            id="equip-shortage",
            label="Check shortages",
            prompt="Which equipment categories have shortages?",
        ),
    ],
    "staff_management": [
        AssistantSuggestion(
            id="staff-onduty",
            label="On-duty staff",
            prompt="Show on-duty staff.",
        ),
        AssistantSuggestion(
            id="staff-by-dept",
            label="Staff by department",
            prompt="Show staff availability by department.",
        ),
    ],
    "patient_transfers": [
        AssistantSuggestion(
            id="trans-pending",
            label="Pending transfers",
            prompt="Show pending transfers.",
        ),
        AssistantSuggestion(
            id="trans-inout",
            label="Incoming vs outgoing",
            prompt="Show incoming and outgoing transfers.",
        ),
        AssistantSuggestion(
            id="trans-status",
            label="Explain transfer statuses",
            prompt="Explain transfer statuses.",
        ),
    ],
    "audit_history": [
        AssistantSuggestion(
            id="audit-cases",
            label="Active emergency cases",
            prompt="How many emergency cases are active?",
        ),
        AssistantSuggestion(
            id="audit-priority",
            label="Priority breakdown",
            prompt="Show current priority distribution.",
        ),
    ],
    "settings": [
        AssistantSuggestion(
            id="set-triage",
            label="Explain triage priorities",
            prompt="Explain triage priority categories.",
        ),
        AssistantSuggestion(
            id="set-status",
            label="Waiting cases summary",
            prompt="How many patients are waiting?",
        ),
    ],
}


def get_contextual_suggestions(page: PageContext) -> list[AssistantSuggestion]:
    """Return clickable suggestions tailored to the active page."""
    return list(SUGGESTIONS_BY_PAGE.get(page, SUGGESTIONS_BY_PAGE["dashboard"]))
