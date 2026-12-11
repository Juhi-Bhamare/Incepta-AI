
# ==========================================
# INCEPTA AI - OUTPUT VALIDATOR
# ==========================================

import re


# Common, recognizable spelling mistakes in technology names.
# Keep this list conservative to minimize false positives.
COMMON_TECHNOLOGY_TYPOS = {
    "streamlt": "streamlit",
    "stremlit": "streamlit",
    "sreamlit": "streamlit",
    "streamlitt": "streamlit",
    "pyhton": "python",
    "pndas": "pandas",
}


def validate_ai_plan(plan_text):
    """Flag known problems anywhere in a generated plan, including task text.

    This is a text-based review, not proof that the plan is correct.
    """
    if not isinstance(plan_text, str) or not plan_text.strip():
        return {
            "status": "invalid_input",
            "warnings": ["The AI response is empty or invalid."],
            "validation_method": "Keyword and common-typo checks only",
            "factually_verified": False,
        }

    warnings = []
    text = plan_text.lower()

    checks = {
        "google-generativeai": (
            "Deprecated Gemini SDK detected. Prefer google-genai."
        ),
        "free forever": (
            "Permanent free-service claim requires verification."
        ),
        "flowise": (
            "No-code tool mentioned. Check the user's coding requirements."
        ),
        "botpress": (
            "No-code tool mentioned. Check the user's coding requirements."
        ),
        "static q&a": (
            "Check whether static Q&A removes requested AI functionality."
        ),
    }

    for phrase, warning in checks.items():
        if phrase in text and warning not in warnings:
            warnings.append(warning)

    # Search the whole plan. Mistakes often appear in a task description,
    # not in the editable technology list.
    for typo, correct_name in COMMON_TECHNOLOGY_TYPOS.items():
        if re.search(r"\b" + re.escape(typo) + r"\b", text):
            warnings.append(
                f"Possible technology-name typo: '{typo}' should likely "
                f"be '{correct_name}'. Review the plan before approval."
            )

    return {
        "status": (
            "needs_review" if warnings else "no_known_issues_flagged"
        ),
        "warnings": warnings,
        "validation_method": "Keyword and common-typo checks only",
        "factually_verified": False,
    }


# ==========================================
# STRUCTURED TECHNOLOGY VALIDATOR
# ==========================================

def validate_technology_stack(plan):
    """Review technology choices and basic secret-file protection."""

    if not isinstance(plan, dict):
        return {
            "status": "invalid_input",
            "warnings": ["The project plan must be a dictionary."],
            "approved": False,
            "factually_verified": False,
        }

    technologies = plan.get("technologies", [])
    project_files = plan.get("project_files", [])
    warnings = []

    if not isinstance(technologies, list) or not isinstance(project_files, list):
        return {
            "status": "invalid_input",
            "warnings": ["Technologies and project files must be lists."],
            "approved": False,
            "factually_verified": False,
        }

    for technology in technologies:
        if not isinstance(technology, str):
            warnings.append("A technology entry is not valid text.")
            continue

        name = technology.lower()

        if (
            "google generative ai sdk" in name
            or "google-generativeai" in name
        ) and "google-genai" not in name:
            warnings.append(
                "Gemini SDK needs correction: use google-genai."
            )

        if "langchain" in name:
            warnings.append(
                "LangChain needs justification. "
                "Avoid it if simple Python is sufficient."
            )

    file_names = [
        item.split(" (", 1)[0].strip().replace("\\", "/").lower()
        for item in project_files
        if isinstance(item, str)
    ]

    # A .gitignore does not by itself guarantee no secrets will be committed.
    # This check only identifies a basic missing safeguard.
    contains_env = any(
        name == ".env" or name.endswith("/.env")
        for name in file_names
    )

    has_gitignore = any(
        name == ".gitignore" or name.endswith("/.gitignore")
        for name in file_names
    )

    if contains_env and not has_gitignore:
        warnings.append(
            "The plan includes .env but does not list "
            ".gitignore. Check secret protection."
        )

    return {
        "status": (
            "needs_review" if warnings else "no_known_issues_flagged"
        ),
        "warnings": list(dict.fromkeys(warnings)),
        "approved": False,
        "factually_verified": False,
    }


# ==========================================
# END OF VALIDATOR
# ==========================================
