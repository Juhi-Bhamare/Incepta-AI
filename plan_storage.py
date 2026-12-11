# ==========================================
# INCEPTA AI - LOCAL PLAN AND CHAT STORAGE
# ==========================================

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from plan_schema import ProjectPlan
from code_generator import (
    GeneratedProject,
    validate_generated_files,
)


# Locate the Incepta AI project folder.
PROJECT_DIR = Path(__file__).resolve().parent

# Folder for locally saved information.
STATE_DIR = PROJECT_DIR / ".incepta_state"

# Existing saved project plan (unchanged filename).
STATE_FILE = STATE_DIR / "plan.json"

# Chat history is stored separately from plans and generated code.
CHAT_HISTORY_FILE = STATE_DIR / "chat_history.json"
CHAT_HISTORY_VERSION = 1
MAX_SAVED_CHAT_MESSAGES = 500

# Separate conversation archive for multiple chats.
CONVERSATIONS_FILE = STATE_DIR / "conversations.json"
CONVERSATIONS_VERSION = 1


# ==========================================
# 1. SAVE PROJECT PLAN
# ==========================================

def save_plan_snapshot(plan, approved=False, origin="gemini"):
    """Save a validated project plan to the computer."""

    valid_plan = ProjectPlan.model_validate(plan)
    STATE_DIR.mkdir(parents=True, exist_ok=True)

    data = {
        "plan": valid_plan.model_dump(),
        "approved": bool(approved),
        "origin": origin,
    }

    temporary_file = STATE_DIR / "plan.tmp"
    temporary_file.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary_file.replace(STATE_FILE)


def load_plan_snapshot():
    """Load a previously saved project plan."""

    if not STATE_FILE.exists():
        return None

    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        valid_plan = ProjectPlan.model_validate(data["plan"])

        return {
            "plan": valid_plan.model_dump(),
            "approved": data.get("approved") is True,
            "origin": data.get("origin", "unknown"),
        }

    except (OSError, ValueError, KeyError, TypeError):
        return None


# ==========================================
# 2. SAVE GENERATED PROJECT CODE
# ==========================================

def save_generated_project_snapshot(plan, generated_project):
    """Save generated code locally without executing it."""

    valid_plan = ProjectPlan.model_validate(plan)
    valid_project = GeneratedProject.model_validate(generated_project)
    validate_generated_files(valid_project)

    STATE_DIR.mkdir(parents=True, exist_ok=True)

    data = {
        "plan": valid_plan.model_dump(),
        "generated_project": valid_project.model_dump(),
    }

    output_file = STATE_DIR / "generated_project.json"
    temporary_file = STATE_DIR / "generated_project.tmp"
    temporary_file.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary_file.replace(output_file)


# ==========================================
# 3. LOAD SAVED GENERATED PROJECT CODE
# ==========================================

def load_generated_project_snapshot(current_plan, approved=False):
    """Load saved code only for the approved project plan."""

    if not approved:
        return None

    output_file = STATE_DIR / "generated_project.json"
    if not output_file.exists():
        return None

    try:
        data = json.loads(output_file.read_text(encoding="utf-8"))
        saved_plan = ProjectPlan.model_validate(data["plan"])
        active_plan = ProjectPlan.model_validate(current_plan)

        if saved_plan != active_plan:
            return None

        project = GeneratedProject.model_validate(data["generated_project"])
        validate_generated_files(project)
        return project.model_dump()

    except (OSError, ValueError, KeyError, TypeError):
        return None


# ==========================================
# 4. VALIDATE CHAT MESSAGES
# ==========================================

def _validate_chat_messages(messages):
    """Keep only the text message format supported by the chat interface."""

    if not isinstance(messages, list):
        raise ValueError("Chat history must be a list of messages.")

    # Keep the latest messages to prevent unlimited storage growth.
    recent_messages = messages[-MAX_SAVED_CHAT_MESSAGES:]
    validated = []

    for index, message in enumerate(recent_messages):
        if not isinstance(message, dict):
            raise ValueError(f"Chat message {index + 1} is not an object.")

        role = message.get("role")
        content = message.get("content")

        if role not in ("user", "assistant") or not isinstance(content, str):
            raise ValueError(
                f"Chat message {index + 1} needs a user/assistant role "
                "and text content."
            )

        # Do not save extra session-state fields or unrelated metadata.
        validated.append({"role": role, "content": content})

    return validated


# ==========================================
# 5. SAVE CHAT HISTORY
# ==========================================

def save_chat_history_snapshot(messages):
    """Save the active conversation as local JSON, without executing content."""

    validated = _validate_chat_messages(messages)
    STATE_DIR.mkdir(parents=True, exist_ok=True)

    data = {
        "version": CHAT_HISTORY_VERSION,
        "messages": validated,
    }

    temporary_file = STATE_DIR / "chat_history.tmp"
    temporary_file.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary_file.replace(CHAT_HISTORY_FILE)


# ==========================================
# 6. LOAD CHAT HISTORY
# ==========================================

def load_chat_history_snapshot():
    """Restore the most recently saved chat, or [] if unavailable/invalid."""

    if not CHAT_HISTORY_FILE.exists():
        return []

    try:
        data = json.loads(CHAT_HISTORY_FILE.read_text(encoding="utf-8"))

        if not isinstance(data, dict) or data.get("version") != CHAT_HISTORY_VERSION:
            return []

        return _validate_chat_messages(data["messages"])

    except (OSError, ValueError, KeyError, TypeError):
        return []


# ==========================================
# 7. CLEAR CHAT HISTORY
# ==========================================

def clear_chat_history_snapshot():
    """Delete only the saved chat; leave saved plans and code untouched."""

    CHAT_HISTORY_FILE.unlink(missing_ok=True)


# ==========================================
# 8. MULTIPLE CONVERSATIONS (CHAT ARCHIVE)
# ==========================================

def _now_utc():
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


def _conversation_title(messages):
    """Use the first user message as a short sidebar title."""
    for message in messages:
        if message["role"] == "user":
            title = " ".join(message["content"].split())
            if title:
                return title[:60].rstrip()
    return "New chat"


def _new_conversation(messages=None):
    """Create a conversation record; no disk writes occur here."""
    validated = _validate_chat_messages(messages or [])
    timestamp = _now_utc()
    return {
        "id": uuid4().hex,
        "title": _conversation_title(validated),
        "created_at": timestamp,
        "updated_at": timestamp,
        "messages": validated,
        "clarification_draft": None,
        "project_state": None,
    }


def _validate_conversation_project_state(state):
    """Validate optional per-chat project data without changing saved content."""
    if state is None:
        return None
    if not isinstance(state, dict):
        raise ValueError("Invalid project state in saved conversation.")

    try:
        valid_plan = ProjectPlan.model_validate(state["plan"])
        approved = state.get("approved")
        origin = state.get("origin")
        generated = state.get("generated_project")
        generated_origin = state.get("generated_origin")
        if not isinstance(approved, bool) or not isinstance(origin, str):
            raise ValueError("Invalid saved project approval or origin.")
        if generated_origin is not None and not isinstance(generated_origin, str):
            raise ValueError("Invalid saved generated project origin.")
        if generated is not None:
            if not approved:
                raise ValueError("Unapproved plan cannot have generated code.")
            validated = GeneratedProject.model_validate(generated)
            validate_generated_files(validated)
        return {
            "plan": valid_plan.model_dump(),
            "approved": approved,
            "origin": origin,
            "generated_project": (
                GeneratedProject.model_validate(generated).model_dump()
                if generated is not None else None
            ),
            "generated_origin": generated_origin,
        }
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("Invalid project state in saved conversation.") from error


def _read_conversation_archive():
    """Read the archive without silently replacing damaged content."""
    if not CONVERSATIONS_FILE.exists():
        return None

    try:
        data = json.loads(CONVERSATIONS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(
            "Unable to read conversations.json. The original archive "
            "was left untouched."
        ) from error

    if (
        not isinstance(data, dict)
        or data.get("version") != CONVERSATIONS_VERSION
        or not isinstance(data.get("conversations"), list)
    ):
        raise ValueError("Unsupported or invalid conversations.json archive.")

    seen_ids = set()
    for item in data["conversations"]:
        if not isinstance(item, dict):
            raise ValueError("Invalid conversation in saved archive.")

        conversation_id = item.get("id")
        if (
            not isinstance(conversation_id, str)
            or not conversation_id
            or conversation_id in seen_ids
            or not isinstance(item.get("title"), str)
            or not isinstance(item.get("created_at"), str)
            or not isinstance(item.get("updated_at"), str)
        ):
            raise ValueError("Invalid conversation metadata in saved archive.")
        seen_ids.add(conversation_id)
        _validate_chat_messages(item.get("messages"))

        # Project state is optional for backwards-compatible chat archives.
        _validate_conversation_project_state(item.get("project_state"))

        draft = item.get("clarification_draft")
        if draft is not None and not isinstance(draft, dict):
            raise ValueError("Invalid conversation draft in saved archive.")

    active_id = data.get("active_id")
    if active_id is not None and active_id not in seen_ids:
        raise ValueError("Active conversation is missing from saved archive.")

    return data


def _write_conversation_archive(archive):
    """Commit a complete archive by atomically replacing a temporary file."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    temporary = STATE_DIR / "conversations.tmp"
    temporary.write_text(
        json.dumps(archive, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(CONVERSATIONS_FILE)


def _ensure_conversation_archive():
    """Create the archive once, importing an existing single chat if present.

    The legacy chat_history.json file is not deleted, even after import.
    """
    existing = _read_conversation_archive()
    if existing is not None:
        return existing

    # The old single-chat file may have been cleared using New Chat.
    # We can import surviving messages, but cannot recover deleted ones.
    legacy_messages = load_chat_history_snapshot()
    first_chat = _new_conversation(legacy_messages)
    archive = {
        "version": CONVERSATIONS_VERSION,
        "active_id": first_chat["id"],
        "conversations": [first_chat],
    }
    _write_conversation_archive(archive)
    return archive


def list_chat_conversations():
    """List saved conversations for the sidebar, newest activity first."""
    archive = _ensure_conversation_archive()
    items = sorted(
        archive["conversations"],
        key=lambda item: item["updated_at"],
        reverse=True,
    )
    return [
        {
            "id": item["id"],
            "title": item["title"],
            "updated_at": item["updated_at"],
        }
        for item in items
    ]


def load_active_chat_conversation():
    """Restore the selected conversation, including its pending draft."""
    archive = _ensure_conversation_archive()
    for item in archive["conversations"]:
        if item["id"] == archive["active_id"]:
            return item.copy()

    # Empty/invalid active selection: create a chat instead of deleting others.
    return create_chat_conversation()


def load_chat_conversation(conversation_id):
    """Find a saved conversation by its stable ID."""
    archive = _ensure_conversation_archive()
    for item in archive["conversations"]:
        if item["id"] == conversation_id:
            return item.copy()
    return None


def create_chat_conversation():
    """Start a new chat while preserving every previous conversation."""
    archive = _ensure_conversation_archive()
    item = _new_conversation()
    archive["conversations"].append(item)
    archive["active_id"] = item["id"]
    _write_conversation_archive(archive)
    return item.copy()


def activate_chat_conversation(conversation_id):
    """Select an earlier chat without changing its saved messages."""
    archive = _ensure_conversation_archive()
    for item in archive["conversations"]:
        if item["id"] == conversation_id:
            archive["active_id"] = conversation_id
            _write_conversation_archive(archive)
            return item.copy()
    raise ValueError("The selected conversation does not exist.")


def save_chat_conversation(conversation_id, messages, clarification_draft=None):
    """Save messages and draft for one chat, leaving other chats unchanged."""
    validated = _validate_chat_messages(messages)
    if clarification_draft is not None and not isinstance(clarification_draft, dict):
        raise ValueError("The pending clarification must be a dictionary or None.")

    archive = _ensure_conversation_archive()
    for item in archive["conversations"]:
        if item["id"] == conversation_id:
            item["messages"] = validated
            item["clarification_draft"] = clarification_draft
            item["title"] = _conversation_title(validated)
            item["updated_at"] = _now_utc()
            _write_conversation_archive(archive)
            return item.copy()
    raise ValueError("The selected conversation does not exist.")


# ==========================================
# 9. PROJECT DATA FOR EACH CONVERSATION
# ==========================================

def _find_conversation(archive, conversation_id):
    """Look up an exact chat ID; never default to a different conversation."""
    for item in archive["conversations"]:
        if item["id"] == conversation_id:
            return item
    raise ValueError("The selected conversation does not exist.")


def load_conversation_project_snapshot(conversation_id):
    """Load only this chat's plan, approval and generated code."""
    archive = _ensure_conversation_archive()
    item = _find_conversation(archive, conversation_id)
    state = _validate_conversation_project_state(item.get("project_state"))
    return deepcopy(state)


def save_conversation_plan_snapshot(
    conversation_id, plan, approved=False, origin="gemini"
):
    """Save a plan in one chat; replacing a plan invalidates its old code."""
    valid_plan = ProjectPlan.model_validate(plan).model_dump()
    if not isinstance(origin, str) or not origin:
        raise ValueError("The plan origin must be a nonempty string.")
    archive = _ensure_conversation_archive()
    item = _find_conversation(archive, conversation_id)
    item["project_state"] = {
        "plan": valid_plan,
        "approved": bool(approved),
        "origin": origin,
        "generated_project": None,
        "generated_origin": None,
    }
    item["updated_at"] = _now_utc()
    _write_conversation_archive(archive)
    return deepcopy(item["project_state"])


def approve_conversation_plan_snapshot(conversation_id):
    """Approve this chat's existing plan, preserving its other data."""
    archive = _ensure_conversation_archive()
    item = _find_conversation(archive, conversation_id)
    state = _validate_conversation_project_state(item.get("project_state"))
    if state is None:
        raise ValueError("This conversation has no project plan to approve.")
    state["approved"] = True
    item["project_state"] = state
    item["updated_at"] = _now_utc()
    _write_conversation_archive(archive)
    return deepcopy(state)


def revoke_conversation_plan_approval(conversation_id):
    """Revoke approval and hide the old generated code for this chat."""
    archive = _ensure_conversation_archive()
    item = _find_conversation(archive, conversation_id)
    state = _validate_conversation_project_state(item.get("project_state"))
    if state is None:
        raise ValueError("This conversation has no project plan.")
    state["approved"] = False
    state["generated_project"] = None
    state["generated_origin"] = None
    item["project_state"] = state
    item["updated_at"] = _now_utc()
    _write_conversation_archive(archive)
    return deepcopy(state)


def save_conversation_generated_project_snapshot(
    conversation_id, plan, generated_project, origin="gemini"
):
    """Attach generated files to their approved plan in the selected chat."""
    valid_plan = ProjectPlan.model_validate(plan)
    valid_project = GeneratedProject.model_validate(generated_project)
    validate_generated_files(valid_project)
    if not isinstance(origin, str) or not origin:
        raise ValueError("The generated code origin must be a nonempty string.")

    archive = _ensure_conversation_archive()
    item = _find_conversation(archive, conversation_id)
    state = _validate_conversation_project_state(item.get("project_state"))
    if state is None or not state["approved"]:
        raise ValueError("Approve this conversation's plan before saving code.")
    if ProjectPlan.model_validate(state["plan"]) != valid_plan:
        raise ValueError("Generated code does not match this conversation's plan.")

    state["generated_project"] = valid_project.model_dump()
    state["generated_origin"] = origin
    item["project_state"] = state
    item["updated_at"] = _now_utc()
    _write_conversation_archive(archive)
    return deepcopy(state)


# ==========================================
# 10. ONE-TIME RECOVERY OF THE OLD GLOBAL PROJECT
# ==========================================

def migrate_legacy_project_once():
    """Recover the last globally saved project as its own chat, once only.

    Old plan.json and generated_project.json are left untouched. We put
    the project in a separate 'Recovered project' chat instead of randomly
    attaching it to the active greeting or a different project's chat.
    """
    archive = _ensure_conversation_archive()
    if archive.get("legacy_project_migrated") is True:
        return None

    saved = load_plan_snapshot()
    recovered_id = None

    if saved is not None:
        state = {
            "plan": ProjectPlan.model_validate(saved["plan"]).model_dump(),
            "approved": saved["approved"],
            "origin": saved["origin"],
            "generated_project": None,
            "generated_origin": None,
        }
        if state["approved"]:
            generated = load_generated_project_snapshot(
                state["plan"], approved=True
            )
            if generated is not None:
                state["generated_project"] = generated
                state["generated_origin"] = "restored"

        # Keep the active chat unchanged. This is a genuinely recovered
        # workspace, not a plan known to belong to the selected chat.
        recovered = _new_conversation()
        short_problem = " ".join(state["plan"].get("problem", "").split())
        recovered["title"] = (
            "Recovered project: " + short_problem[:41]
            if short_problem else "Recovered project"
        )
        recovered["project_state"] = state
        archive["conversations"].append(recovered)
        recovered_id = recovered["id"]

    archive["legacy_project_migrated"] = True
    _write_conversation_archive(archive)
    return recovered_id


# ==========================================
# END OF LOCAL PLAN AND CHAT STORAGE
# ==========================================
