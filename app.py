# ==========================================
# INCEPTA AI - CLEAN CHAT INTERFACE
# From first thought to first build.
# ==========================================

import json
from copy import deepcopy

import streamlit as st
from google import genai
from google.genai import types
from pydantic import BaseModel, Field


# Ask no more than three clarification questions per project idea.
MAX_CLARIFICATION_QUESTIONS = 3
GEMINI_MODEL = "gemini-3.5-flash"


class RequirementCheck(BaseModel):
    """Structured decision on whether one more requirement is essential."""

    ready: bool
    question: str = Field(
        description="One concise question if clarification is essential; otherwise empty."
    )

from planner import (
    create_project_brief,
    analyze_project_idea,
    create_mvp_plan,
    create_ai_planning_prompt,
)
from validator import validate_ai_plan, validate_technology_stack
from plan_schema import ProjectPlan
from code_generator import generate_starter_code
from code_checker import check_generated_code
from project_exporter import create_project_zip
from plan_storage import (
    list_chat_conversations,
    load_active_chat_conversation,
    create_chat_conversation,
    activate_chat_conversation,
    save_chat_conversation,
    load_conversation_project_snapshot,
    save_conversation_plan_snapshot,
    approve_conversation_plan_snapshot,
    revoke_conversation_plan_approval,
    save_conversation_generated_project_snapshot,
    migrate_legacy_project_once,
)


# ==========================================
# 1. HELPERS
# ==========================================

def plan_identifier(plan):
    """Represent a plan consistently when matching saved code."""
    return json.dumps(plan, sort_keys=True, ensure_ascii=False)


def collect_warnings(plan):
    """Combine existing keyword and technology checks."""
    basic = validate_ai_plan(json.dumps(plan, ensure_ascii=False))
    technical = validate_technology_stack(plan)
    return list(dict.fromkeys(basic["warnings"] + technical["warnings"]))


def save_current_plan(plan, origin="gemini"):
    """Save a plan to this chat, requiring fresh approval after any change."""
    checked = ProjectPlan.model_validate(plan).model_dump()
    conversation_id = st.session_state.get("active_conversation_id")
    if not conversation_id:
        raise ValueError("Open a saved conversation before creating a plan.")

    # Commit to disk first. If storage fails, the old plan stays in the UI.
    save_conversation_plan_snapshot(
        conversation_id, checked, approved=False, origin=origin
    )
    st.session_state["pending_plan"] = checked
    st.session_state["plan_warnings"] = collect_warnings(checked)
    st.session_state["plan_approved"] = False
    st.session_state["plan_origin"] = origin
    st.session_state["plan_revision"] = st.session_state.get("plan_revision", 0) + 1
    st.session_state["show_plan"] = True
    st.session_state["show_code"] = False
    for key in ("generated_project", "generated_for_plan", "generated_origin"):
        st.session_state.pop(key, None)


def save_active_conversation():
    """Persist this conversation and its unfinished requirements draft."""
    conversation_id = st.session_state.get("active_conversation_id")
    if not conversation_id:
        st.error("Chat history is unavailable. Your messages are not being saved.")
        return False

    try:
        save_chat_conversation(
            conversation_id,
            st.session_state["messages"],
            st.session_state.get("clarification_draft"),
        )
        return True
    except (OSError, ValueError, TypeError) as error:
        st.error(
            "Could not save this conversation. Other conversations were "
            f"left unchanged ({type(error).__name__})."
        )
        return False


def add_message(role, content):
    """Append a message and save it to the selected conversation."""
    st.session_state["messages"].append({"role": role, "content": content})
    save_active_conversation()


def open_conversation(conversation):
    """Restore this chat and ONLY this chat's project, approval and code."""
    # Read and validate before changing the current Streamlit session.
    project_state = load_conversation_project_snapshot(conversation["id"])
    st.session_state["active_conversation_id"] = conversation["id"]
    st.session_state["messages"] = deepcopy(conversation["messages"])
    st.session_state["clarification_draft"] = deepcopy(
        conversation.get("clarification_draft")
    )
    st.session_state["show_plan"] = False
    st.session_state["show_code"] = False
    st.session_state["plan_revision"] = st.session_state.get("plan_revision", 0) + 1

    # Remove the previous chat's data, even when this chat has no plan.
    for key in (
        "pending_plan", "plan_warnings", "plan_approved", "plan_origin",
        "generated_project", "generated_for_plan", "generated_origin",
    ):
        st.session_state.pop(key, None)

    if project_state is None:
        return

    plan = project_state["plan"]
    warnings = collect_warnings(plan)
    st.session_state["pending_plan"] = plan
    st.session_state["plan_warnings"] = warnings
    st.session_state["plan_origin"] = project_state["origin"]
    st.session_state["plan_approved"] = bool(project_state["approved"] and not warnings)

    # If validation rules changed, invalidate only this chat's approval/code.
    if project_state["approved"] and warnings:
        revoke_conversation_plan_approval(conversation["id"])
        return

    generated = project_state.get("generated_project")
    if generated is not None and st.session_state["plan_approved"]:
        st.session_state["generated_project"] = generated
        st.session_state["generated_for_plan"] = plan_identifier(plan)
        st.session_state["generated_origin"] = (
            project_state.get("generated_origin") or "restored"
        )


def start_new_chat():
    """Create a separate chat instead of deleting the current one."""
    if not save_active_conversation():
        return False
    try:
        conversation = create_chat_conversation()
    except (OSError, ValueError, TypeError) as error:
        st.error(
            f"Could not create a new chat ({type(error).__name__}). "
            "The existing conversation remains available."
        )
        return False
    open_conversation(conversation)
    return True


def switch_to_chat(conversation_id):
    """Save the active chat before switching to an earlier conversation."""
    if conversation_id == st.session_state.get("active_conversation_id"):
        return True
    if not save_active_conversation():
        return False
    try:
        selected = activate_chat_conversation(conversation_id)
    except (OSError, ValueError, TypeError) as error:
        st.error(f"Could not open the selected chat ({type(error).__name__}).")
        return False
    open_conversation(selected)
    return True


def summarize_plan(plan):
    """Build a readable chat summary from Gemini's structured plan."""
    technologies = ", ".join(plan["technologies"])
    steps = "\n".join(
        f"{number}. **{task['title']}**: {task['deliverable']}"
        for number, task in enumerate(plan["tasks"], start=1)
    )
    return (
        "I've drafted a starter project plan.\n\n"
        f"**Problem:** {plan['problem']}\n\n"
        f"**Main feature:** {plan['main_feature']}\n\n"
        f"**Technologies:** {technologies}\n\n"
        f"**Development steps**\n\n{steps}\n\n"
        "You can review, edit, and approve the plan below. "
        "AI recommendations have not been independently verified."
    )


def client_for_gemini():
    """Connect using the existing Streamlit secret and limited retries."""
    return genai.Client(
        api_key=st.secrets["GEMINI_API_KEY"],
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(
                attempts=1,
                initial_delay=2.0,
                max_delay=6.0,
                http_status_codes=[503],
            )
        ),
    )


def current_project_settings():
    """Read current sidebar selections so follow-ups use the latest preferences."""
    return {
        "experience": st.session_state["setting_experience"],
        "purpose": st.session_state["setting_purpose"],
        "budget": st.session_state["setting_budget"],
        "deadline": st.session_state["setting_deadline"],
        "users": st.session_state["setting_users"].strip(),
        "feature": st.session_state["setting_feature"].strip(),
        "success": st.session_state["setting_success"].strip(),
    }


def requirements_context(draft):
    """Build a single prompt from the original idea and chat answers."""
    lines = ["ORIGINAL PROJECT IDEA:", draft["idea"]]
    if draft["answers"]:
        lines.append("\nFOLLOW-UP REQUIREMENTS:")
        for item in draft["answers"]:
            lines.extend([f"Question: {item['question']}", f"Answer: {item['answer']}"])
    return "\n".join(lines)


def check_requirements(draft):
    """Use Gemini to ask at most one necessary, targeted follow-up."""
    settings = current_project_settings()
    answered = {"original_idea": draft["idea"], "answers": draft["answers"]}
    prompt = (
        "Review this project idea and decide if one IMPORTANT detail must be "
        "clarified before preparing a practical MVP plan.\n\n"
        f"PROJECT CONVERSATION:\n{json.dumps(answered, ensure_ascii=False, indent=2)}\n\n"
        f"SIDEBAR SETTINGS:\n{json.dumps(settings, ensure_ascii=False, indent=2)}\n\n"
        "Do not repeat questions that the user already answered or that the sidebar "
        "already covers. Ask only if the missing answer substantially affects the "
        "main feature, target users, deployment, inputs, or architecture. "
        "For a sufficiently specific idea (such as a basic expense tracker with "
        "categories and monthly summaries), mark ready=true. Do not require "
        "details that can be handled with sensible defaults. If a key detail is "
        "missing, mark ready=false and ask ONE short, specific question. "
        "No lists of questions. Do not ask about budget, deadline, experience or "
        "purpose when those values already appear in the sidebar. "
        "If ready=true, set question to an empty string."
    )
    with client_for_gemini() as client:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=(
                    "You are the requirements analyst for Incepta AI. "
                    "Ask focused questions only when essential. Prefer proceeding "
                    "with a reasonable MVP rather than interviewing endlessly. "
                    "Return the required structured response."
                ),
                response_mime_type="application/json",
                response_schema=RequirementCheck,
            ),
        )
    if not response.text:
        raise ValueError("Gemini returned an empty requirements response.")
    return RequirementCheck.model_validate_json(response.text)


def continue_project_conversation(user_text):
    """Review requirements, collect one answer at a time, then make a plan."""
    draft = st.session_state.get("clarification_draft")

    if draft is None:
        # A new idea must not overwrite a saved approved plan until a new plan exists.
        draft = {"idea": user_text, "answers": [], "question": "", "asked": 0, "stage": "review"}
        st.session_state["clarification_draft"] = draft
        st.session_state["show_plan"] = False
        st.session_state["show_code"] = False
    elif draft["stage"] == "awaiting_answer" and user_text.casefold().strip() == "retry":
        add_message("assistant", draft["question"] + "\n\n*Reply with your preference, or type `skip`.*")
        return
    elif draft["stage"] == "awaiting_answer":
        answer = user_text
        if user_text.casefold().strip() in {"skip", "not sure", "you decide"}:
            answer = "No preference; choose a practical default."
        draft["answers"].append({"question": draft["question"], "answer": answer})
        draft["question"] = ""
        draft["stage"] = "review"
    elif user_text.casefold().strip() != "retry":
        # Treat extra information during a pending request as new context.
        draft["answers"].append({"question": "Additional requirement", "answer": user_text})
        if draft["stage"] != "plan":
            draft["stage"] = "review"

    if draft["stage"] == "review":
        if draft["asked"] < MAX_CLARIFICATION_QUESTIONS:
            with st.spinner("Checking project requirements..."):
                try:
                    result = check_requirements(draft)
                except Exception as error:
                    show_gemini_issue("requirements review", error)
                    return

            if not result.ready and result.question.strip():
                draft["question"] = result.question.strip()
                draft["asked"] += 1
                draft["stage"] = "awaiting_answer"
                add_message("assistant", draft["question"] + "\n\n*You can reply `skip` if you want me to choose a sensible default.*")
                return

        # Either enough detail exists or the maximum question count was reached.
        draft["stage"] = "plan"

    if draft["stage"] == "plan":
        with st.spinner("Gemini is preparing your project plan..."):
            try:
                plan = generate_plan_from_prompt(requirements_context(draft))
                save_current_plan(plan, "gemini")
                st.session_state["clarification_draft"] = None
                add_message("assistant", summarize_plan(plan))
            except Exception as error:
                show_gemini_issue("project planning", error)


def show_gemini_issue(stage, error):
    """Keep the unfinished conversation available after API failure."""
    if "503" in str(error):
        add_message(
            "assistant",
            f"Gemini is temporarily unavailable (503) during {stage}. "
            "Your existing saved project is unchanged. Type `retry` to continue.",
        )
    else:
        add_message(
            "assistant",
            f"I couldn't complete {stage} ({type(error).__name__}). "
            "Your existing saved project is unchanged. Type `retry` to try again.",
        )


def generate_plan_from_prompt(idea):
    """Use chat text AND sidebar preferences to request a Gemini plan."""
    experience = st.session_state["setting_experience"]
    purpose = st.session_state["setting_purpose"]
    budget = st.session_state["setting_budget"]
    deadline = st.session_state["setting_deadline"]
    intended_users = st.session_state["setting_users"].strip()
    main_feature = st.session_state["setting_feature"].strip()
    success_criteria = st.session_state["setting_success"].strip()

    brief = create_project_brief(
        idea=idea,
        experience=experience,
        budget=budget,
        deadline=deadline,
    )
    analysis = analyze_project_idea(
        brief,
        intended_users=intended_users,
        main_feature=main_feature,
        success_criteria=success_criteria,
    )
    mvp_plan = create_mvp_plan(brief, analysis)
    planning_prompt = create_ai_planning_prompt(brief, analysis, mvp_plan)

    # These values come from visible settings, rather than hidden assumptions.
    planning_prompt += (
        "\n\nPROJECT SETTINGS SELECTED IN THE APP:\n"
        f"Experience level: {experience}\n"
        f"Purpose: {purpose}\n"
        f"Maximum budget: INR {budget}\n"
        f"Time available: {deadline} days\n"
        f"Intended users (optional): {intended_users or 'Not specified'}\n"
        f"Must-have feature (optional): {main_feature or 'Not specified'}\n"
        f"Success criteria (optional): {success_criteria or 'Not specified'}\n"
        "Use the chat message as the main source for project requirements. "
        "If it explicitly contradicts an app default, follow the explicit "
        "request and identify any conflict rather than silently changing "
        "the requested feature. Do not pretend you verified prices or APIs."
    )

    with client_for_gemini() as client:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=planning_prompt,
            config=types.GenerateContentConfig(
                system_instruction=(
                    "You are Incepta AI, a practical code-first software "
                    "project builder. Use the user's idea and the sidebar "
                    "requirements to propose a realistic MVP suited to its "
                    "purpose and experience level. Prefer small, necessary "
                    "libraries and Python when appropriate. Do not silently "
                    "remove any requested AI features. Use google-genai rather "
                    "than deprecated google-generativeai. Avoid LangChain "
                    "unless genuinely required. Include .gitignore if .env "
                    "is recommended. Mark any cost and availability claims "
                    "as unverified without research. Do not claim code was "
                    "executed. Return data matching the project schema."
                ),
                response_mime_type="application/json",
                response_schema=ProjectPlan,
            ),
        )

    if not response.text:
        raise ValueError("Gemini returned an empty project plan.")
    return ProjectPlan.model_validate_json(response.text).model_dump()


def generate_and_save_code():
    """Request starter code only for an approved, warning-free plan."""
    plan = st.session_state.get("pending_plan")
    if not plan or not st.session_state.get("plan_approved"):
        raise ValueError("Approve a project plan before generating code.")
    if collect_warnings(plan):
        raise ValueError("Resolve the plan's warnings before generating code.")

    with client_for_gemini() as client:
        result = generate_starter_code(client, plan)

    # Save code against the approved plan of THIS conversation only.
    save_conversation_generated_project_snapshot(
        st.session_state["active_conversation_id"], plan, result, origin="gemini"
    )
    st.session_state["generated_project"] = result
    st.session_state["generated_for_plan"] = plan_identifier(plan)
    st.session_state["generated_origin"] = "gemini"
    st.session_state["show_code"] = True
    return result


# ==========================================
# 2. PAGE AND VISUAL DESIGN
# ==========================================

st.set_page_config(
    page_title="Incepta AI",
    page_icon="💡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Keep Streamlit's header/toggle visible. The sidebar can be collapsed.
st.markdown(
    """
    <style>
    header[data-testid="stHeader"] {
        background: transparent;
    }
    /* Keep stToolbar visible: it contains the sidebar reopen button
       in recent Streamlit releases. Hide only decorative elements. */
    [data-testid="stDecoration"],
    #MainMenu,
    footer {
        display: none !important;
    }

    .block-container {
        max-width: 880px !important;
        padding: 2rem 1.2rem 8rem !important;
    }

    .incepta-welcome {
        min-height: 68vh;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
        gap: 0.8rem;
    }
    .incepta-welcome h1 {
        font-size: clamp(2.7rem, 6vw, 4rem);
        font-weight: 700;
        letter-spacing: -0.045em;
        margin: 0;
        line-height: 1.15;
    }
    .incepta-welcome p {
        font-size: 1.13rem;
        color: #a3a3a3;
        margin: 0;
    }

    [data-testid="stChatInput"] {
        max-width: 880px;
        margin: 0 auto;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==========================================
# 3. SESSION STATE AND PERSISTENCE
# ==========================================

# Migrate the old global plan/code at most once, into a dedicated chat.
# The previous plan.json and generated_project.json files remain untouched.
try:
    migrate_legacy_project_once()
except (OSError, ValueError, TypeError) as error:
    st.error(
        "Could not import the older shared project into the chat archive "
        f"({type(error).__name__}). Existing files were not deleted."
    )

# On a browser refresh or server restart, restore the selected chat and its
# own project rather than loading the former shared global plan.
if "active_conversation_id" not in st.session_state:
    try:
        active_conversation = load_active_chat_conversation()
        open_conversation(active_conversation)
    except (OSError, ValueError, TypeError) as error:
        st.session_state["active_conversation_id"] = None
        st.session_state["messages"] = []
        st.session_state["clarification_draft"] = None
        st.error(
            "Couldn't restore the selected conversation and its project "
            f"({type(error).__name__}). Saved files were left untouched."
        )

if "messages" not in st.session_state:
    st.session_state["messages"] = []
if "plan_revision" not in st.session_state:
    st.session_state["plan_revision"] = 0
if "show_plan" not in st.session_state:
    st.session_state["show_plan"] = False
if "show_code" not in st.session_state:
    st.session_state["show_code"] = False
if "clarification_draft" not in st.session_state:
    st.session_state["clarification_draft"] = None

# Revalidate the active chat on reruns. Approval and code are revoked only in
# this conversation when stricter validation rules flag an approved plan.
if st.session_state.get("pending_plan"):
    plan = st.session_state["pending_plan"]
    warnings = collect_warnings(plan)
    st.session_state["plan_warnings"] = warnings
    if warnings and st.session_state.get("plan_approved"):
        try:
            revoke_conversation_plan_approval(
                st.session_state["active_conversation_id"]
            )
        except (OSError, ValueError, TypeError) as error:
            st.error(
                "Could not safely revoke an invalid project's approval "
                f"({type(error).__name__}). No generation is allowed."
            )
            st.stop()
        st.session_state["plan_approved"] = False
        for key in ("generated_project", "generated_for_plan", "generated_origin"):
            st.session_state.pop(key, None)


# ==========================================
# 4. COLLAPSIBLE PROJECT SETTINGS SIDEBAR
# ==========================================

with st.sidebar:
    st.markdown("### 💡 Incepta AI")
    st.caption("From first thought to first build.")

    if st.button("＋ New chat", use_container_width=True, key="sidebar_new_chat"):
        if start_new_chat():
            st.rerun()

    st.caption("Recent chats")
    try:
        recent_chats = list_chat_conversations()
    except (OSError, ValueError, TypeError) as error:
        recent_chats = []
        st.error(f"Chat archive unavailable ({type(error).__name__}).")

    for chat in recent_chats:
        is_active = chat["id"] == st.session_state.get("active_conversation_id")
        display_title = chat["title"] or "New chat"
        if len(display_title) > 45:
            display_title = display_title[:42].rstrip() + "..."
        label = ("● " if is_active else "") + display_title
        if st.button(
            label,
            use_container_width=True,
            key=f"open_saved_chat_{chat['id']}",
            help="Current conversation" if is_active else "Open this conversation",
        ):
            if switch_to_chat(chat["id"]):
                st.rerun()

    st.divider()
    if st.button(
        "Review saved project",
        use_container_width=True,
        disabled=not bool(st.session_state.get("pending_plan")),
        key="sidebar_review_plan",
    ):
        st.session_state["show_plan"] = True
        st.rerun()

    st.divider()
    st.subheader("Project requirements")
    st.caption("Set your preferences. Incepta AI will ask for any essential missing details in chat.")

    st.selectbox(
        "Experience level",
        ["Beginner", "Intermediate", "Advanced"],
        key="setting_experience",
    )

    st.selectbox(
        "Why are you building it?",
        [
            "Portfolio / resume",
            "College project",
            "Internship assignment",
            "Startup / business MVP",
            "Personal learning",
            "Other",
        ],
        key="setting_purpose",
    )

    st.number_input(
        "Maximum budget (₹)",
        min_value=0,
        value=0,
        step=100,
        key="setting_budget",
    )

    st.number_input(
        "Deadline (days)",
        min_value=1,
        value=7,
        step=1,
        key="setting_deadline",
    )

    with st.expander("Additional requirements (optional)"):
        st.text_input("Who will use the project?", key="setting_users")
        st.text_input("Must-have feature", key="setting_feature")
        st.text_input("How will you measure success?", key="setting_success")

    st.divider()
    st.caption(
        "Your selections guide Gemini's plan. Each chat saves its own "
        "plan and generated files."
    )


# ==========================================
# 5. CHAT INPUT AND REQUEST PROCESSING
# ==========================================

user_prompt = st.chat_input("Describe the project you want to build...")

if user_prompt and user_prompt.strip():
    idea = user_prompt.strip()
    command = idea.casefold().strip().rstrip(".!?")
    add_message("user", idea)

    if command in {"hi", "hello", "hey"}:
        add_message(
            "assistant",
            "Tell me what you'd like to build. I can draft a project plan "
            "and generate starter files after you approve it.",
        )

    elif command in {"load sample plan", "sample plan"}:
        sample = ProjectPlan.model_validate({
            "problem": "Students need academic assistance",
            "intended_users": "College students",
            "main_feature": "AI-powered question answering",
            "technologies": ["Python", "google-genai", "LangChain"],
            "project_files": ["app.py", ".env"],
            "tasks": [{
                "title": "Build chatbot",
                "deliverable": "Working chatbot",
                "test": "Ask a sample question",
            }],
            "risks": ["API may be unavailable"],
            "unverified_claims": [],
        }).model_dump()
        save_current_plan(sample, "sample")
        st.session_state["clarification_draft"] = None
        add_message("assistant", "I loaded an offline sample plan for testing.")

    elif command in {"preview sample code", "sample code"}:
        plan = st.session_state.get("pending_plan")
        if not plan or not st.session_state.get("plan_approved"):
            st.session_state["show_plan"] = bool(plan)
            add_message("assistant", "Approve a project plan first, then I can show sample code.")
        else:
            sample_code = {
                "files": [{
                    "path": "hello.py",
                    "content": "print('Hello from Incepta AI!')\n",
                    "explanation": "Offline sample for testing the preview.",
                }],
                "instructions": ["This is sample code, not Gemini-generated code."],
            }
            save_conversation_generated_project_snapshot(
                st.session_state["active_conversation_id"],
                plan, sample_code, origin="sample"
            )
            st.session_state["generated_project"] = sample_code
            st.session_state["generated_for_plan"] = plan_identifier(plan)
            st.session_state["generated_origin"] = "sample"
            st.session_state["show_code"] = True
            add_message("assistant", "Here is a sample Python file, generated without Gemini.")

    elif command in {"show my plan", "show plan", "review plan"}:
        if st.session_state.get("pending_plan"):
            st.session_state["show_plan"] = True
            add_message("assistant", "Here is your saved project plan.")
        else:
            add_message("assistant", "No saved plan yet. Describe your project idea to create one.")

    elif command in {"show code", "show my code", "show generated code"}:
        if st.session_state.get("generated_project") and st.session_state.get("plan_approved"):
            st.session_state["show_code"] = True
            add_message("assistant", "Here are your saved starter files.")
        else:
            add_message("assistant", "No approved generated code is available yet.")

    elif command in {"generate code", "generate project code", "build project"}:
        if not st.session_state.get("plan_approved"):
            st.session_state["show_plan"] = bool(st.session_state.get("pending_plan"))
            add_message("assistant", "Please review and approve a project plan first.")
        else:
            with st.spinner("Gemini is generating starter code..."):
                try:
                    result = generate_and_save_code()
                    add_message(
                        "assistant",
                        f"Gemini returned {len(result['files'])} starter file(s). "
                        "The code has not been executed. Review it below.",
                    )
                except Exception as error:
                    if "503" in str(error):
                        add_message("assistant", "Gemini is temporarily unavailable (503). Your saved plan is unchanged.")
                    else:
                        add_message("assistant", f"Code generation failed ({type(error).__name__}). No new files were created.")

    elif command in {"new chat", "clear chat"}:
        # Chat commands create a new archived conversation, too.
        if start_new_chat():
            st.rerun()

    elif command == "retry" and not st.session_state.get("clarification_draft"):
        add_message("assistant", "There is no unfinished project request to retry. Describe a project idea to start.")

    elif command in {"generate plan", "create plan", "plan now"} and st.session_state.get("clarification_draft"):
        # Let the user bypass further questions, including a pending answer.
        draft = st.session_state["clarification_draft"]
        draft["question"] = ""
        draft["stage"] = "plan"
        continue_project_conversation("retry")

    else:
        # Preserve the initial idea and follow-up answers across chat turns.
        continue_project_conversation(idea)

    # Save the latest draft even if a response didn't append a chat message.
    # Refresh the sidebar so the first user message becomes the chat title.
    save_active_conversation()
    st.rerun()


# ==========================================
# 5. CLEAN WELCOME OR CONVERSATION
# ==========================================

if not st.session_state["messages"]:
    # One centered heading, one subtitle, and Streamlit's bottom chat box.
    st.markdown(
        '<div class="incepta-welcome">'
        '<h1>Incepta AI</h1>'
        '<p>Your AI project-building workspace</p>'
        '</div>',
        unsafe_allow_html=True,
    )
else:
    for message in st.session_state["messages"]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])


# ==========================================
# 6. CONTEXTUAL PLAN REVIEW IN THE CHAT
# ==========================================

if st.session_state.get("show_plan") and st.session_state.get("pending_plan"):
    plan = st.session_state["pending_plan"]
    warnings = st.session_state.get("plan_warnings", [])

    with st.chat_message("assistant"):
        st.markdown("**Project plan review**")
        if st.session_state.get("plan_origin") == "sample":
            st.caption("Offline sample plan, not Gemini-generated.")

        with st.expander("View complete project plan", expanded=False):
            st.json(plan)

        if warnings:
            st.warning("Please review and resolve these flagged issues before approval.")
            for warning in warnings:
                st.write(f"⚠️ {warning}")
        else:
            st.caption("No known issues were flagged. This does not verify the plan's accuracy.")

        if not st.session_state.get("plan_approved"):
            with st.expander("Edit technologies, files and development tasks"):
                revision = st.session_state["plan_revision"]

                with st.form(key=f"plan_edit_form_{revision}"):
                    technologies = st.text_area(
                        "Technologies (one per line)",
                        value="\n".join(plan["technologies"]),
                        key=f"technology_editor_{revision}",
                        height=140,
                    )
                    files = st.text_area(
                        "Project files (one per line)",
                        value="\n".join(plan["project_files"]),
                        key=f"file_editor_{revision}",
                        height=140,
                    )

                    st.markdown("#### Development tasks")
                    st.caption(
                        "Edit a task's title, deliverable or test. "
                        "For example, correct `streamlt` to `streamlit` "
                        "in the affected deliverable."
                    )

                    task_edits = []
                    for index, task in enumerate(plan["tasks"]):
                        st.markdown(f"**Task {index + 1}**")
                        task_title = st.text_input(
                            f"Task {index + 1} title",
                            value=task["title"],
                            key=f"task_title_{revision}_{index}",
                        )
                        task_deliverable = st.text_area(
                            f"Task {index + 1} deliverable",
                            value=task["deliverable"],
                            key=f"task_deliverable_{revision}_{index}",
                            height=100,
                        )
                        task_test = st.text_area(
                            f"Task {index + 1} test",
                            value=task["test"],
                            key=f"task_test_{revision}_{index}",
                            height=100,
                        )
                        task_edits.append({
                            "title": task_title.strip(),
                            "deliverable": task_deliverable.strip(),
                            "test": task_test.strip(),
                        })

                    submitted = st.form_submit_button("Save plan changes")

                if submitted:
                    # Work from a fresh copy so an invalid edit does not
                    # modify the active approved-plan snapshot.
                    updated = dict(plan)
                    updated["technologies"] = [
                        value.strip() for value in technologies.splitlines() if value.strip()
                    ]
                    updated["project_files"] = [
                        value.strip() for value in files.splitlines() if value.strip()
                    ]
                    updated["tasks"] = task_edits

                    try:
                        if not updated["technologies"] or not updated["project_files"]:
                            raise ValueError("Technologies and project files cannot be empty.")
                        if not updated["tasks"] or any(
                            not task["title"] or not task["deliverable"] or not task["test"]
                            for task in updated["tasks"]
                        ):
                            raise ValueError("Every development task needs a title, deliverable and test.")

                        updated = ProjectPlan.model_validate(updated).model_dump()
                        save_current_plan(
                            updated,
                            st.session_state.get("plan_origin", "edited"),
                        )
                        st.rerun()
                    except ValueError as error:
                        st.error(f"Invalid plan: {error}")

            if st.button("Approve project plan", disabled=bool(warnings), key="approve_chat_plan"):
                try:
                    approve_conversation_plan_snapshot(
                        st.session_state["active_conversation_id"]
                    )
                except (OSError, ValueError, TypeError) as error:
                    st.error(f"Unable to save approval ({type(error).__name__}).")
                else:
                    st.session_state["plan_approved"] = True
                    st.rerun()
        else:
            st.success("Plan approved.")
            if st.button("Generate project code with Gemini", key="generate_chat_code"):
                with st.spinner("Gemini is generating starter code..."):
                    try:
                        result = generate_and_save_code()
                        add_message(
                            "assistant",
                            f"Gemini returned {len(result['files'])} starter file(s). "
                            "Review the code and syntax results below.",
                        )
                        st.rerun()
                    except Exception as error:
                        if "503" in str(error):
                            st.error("Gemini is temporarily unavailable (503). Your plan remains approved.")
                        else:
                            st.error(f"Code generation failed: {type(error).__name__}")


# ==========================================
# 7. GENERATED CODE DISPLAYED AS CHAT OUTPUT
# ==========================================

active_plan = st.session_state.get("pending_plan")
generated = st.session_state.get("generated_project")

if (
    st.session_state.get("show_code")
    and st.session_state.get("plan_approved")
    and active_plan is not None
    and generated is not None
    and st.session_state.get("generated_for_plan") == plan_identifier(active_plan)
):
    with st.chat_message("assistant"):
        st.markdown("**Generated project files**")
        origin = st.session_state.get("generated_origin", "unknown")
        if origin == "restored":
            st.caption("Previously saved files; their original source was not recorded.")
        elif origin == "sample":
            st.caption("Offline sample code, not Gemini-generated.")
        else:
            st.caption("Gemini-generated starter code. Not executed or functionally verified.")

        results = check_generated_code(generated)
        for result in results:
            detail = f"`{result['file']}`: {result['message']}"
            if result["status"] == "passed":
                st.success(detail)
            elif result["status"] == "failed":
                st.error(detail)
            else:
                st.info(detail)

        for file in generated["files"]:
            with st.expander(f"{file['path']}", expanded=True):
                language = "python" if file["path"].lower().endswith(".py") else "text"
                st.code(file["content"], language=language)
                st.caption(file["explanation"])

        if generated.get("instructions"):
            with st.expander("Project instructions"):
                for instruction in generated["instructions"]:
                    st.write(instruction)

        st.caption("Syntax validation does not establish code safety or correctness.")
        try:
            zip_data = create_project_zip(generated)
        except (ValueError, TypeError, KeyError) as error:
            st.error(f"ZIP export blocked: {error}")
        else:
            st.download_button(
                "Download project ZIP",
                data=zip_data,
                file_name="incepta_generated_project.zip",
                mime="application/zip",
                key="download_chat_project",
            )

# ==========================================
# END OF INCEPTA AI
# ==========================================
