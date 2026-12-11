# Incepta AI

**From first thought to first build.**

Incepta AI is a local-first, AI-assisted project-planning and starter-code generation workspace built with Python, Streamlit, and Google's Gemini API. It helps turn a project idea into an editable implementation plan, then produces a downloadable starter project after the user approves that plan.

> **Status:** Portfolio MVP (v0.1.0). Generated code is reviewed with static checks but is **not** automatically executed, tested, or guaranteed to work.

## Features

- **Conversational requirements gathering:** Describe an idea naturally; Incepta AI can ask targeted follow-up questions before planning.
- **Structured project plans:** Generate an MVP plan with intended users, main feature, technology stack, files, development tasks, risks, and unverified claims.
- **Human approval:** Inspect and edit technologies, filenames, and task details before approving a plan.
- **Multi-file starter-code generation:** Generate up to 10 files matching the approved plan using Gemini.
- **Static checks:** Check Python syntax and flag selected import, dependency, and incomplete-implementation issues without running generated code.
- **ZIP export:** Download the generated starter project for inspection and local development.
- **Conversation history:** Reopen previous chats after refreshing or restarting the application.
- **Independent project workspaces:** Store a plan and generated files for each conversation locally.

## How it works

1. **Describe** your project in the chat and optionally set experience, budget, timeline, and other requirements in the sidebar.
2. **Clarify** important requirements when prompted.
3. **Review** the generated plan and edit it if necessary.
4. **Approve** the plan to authorize code generation.
5. **Generate and inspect** starter files and static-check messages.
6. **Download** the project ZIP, install its dependencies, and test it separately.

Incepta AI does **not** automatically execute generated code or deploy generated applications.

## Tech stack

| Area | Technology |
| --- | --- |
| User interface | Streamlit |
| Programming language | Python |
| AI planning and code generation | Gemini API via `google-genai` |
| Structured outputs and validation | Pydantic |
| Local project and chat persistence | JSON files |
| Code analysis | Python `ast` and additional static checks |
| Project export | ZIP archive generation |

The configured generation model is `gemini-3.5-flash`. **Gemini model availability and API usage terms depend on the API key and account**; verify access before running the app.

## Getting started

### Requirements

- Python 3.11 or a compatible Python version for the packages in `requirements.txt`
- Internet access for Gemini API requests
- A Gemini API key with access to the configured model

### Installation (Windows PowerShell)

```powershell
# Run from the folder containing app.py and requirements.txt
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create a local Streamlit secrets file at `.streamlit/secrets.toml` containing:

```toml
GEMINI_API_KEY = "your_api_key_here"
```

The application reads its API key from Streamlit secrets. **Never commit a real API key or secrets file.** The repository's `.gitignore` excludes `.streamlit/secrets.toml`.

### Start the app

```powershell
python -m streamlit run app.py
```

Open the local URL shown by Streamlit, usually `http://localhost:8501`.

## Project structure

```text
Incepta-AI/
├── app.py                 # Streamlit interface and user workflow
├── planner.py             # Project brief, analysis, and MVP planning helpers
├── plan_schema.py         # Pydantic project-plan schema
├── validator.py           # Project-plan and technology checks
├── code_generator.py      # Structured Gemini starter-code generation
├── code_checker.py        # Static analysis of generated files
├── project_exporter.py    # ZIP generation
├── plan_storage.py        # Local chats, plans, and generated-code persistence
├── requirements.txt       # Python dependencies
├── test_planner.py         # Planner tests
├── test_code_generator.py # Code generator tests
├── .gitignore
└── README.md
```

The application also creates `.incepta_state/` for local conversation and project data. This directory is excluded from Git.

## Testing and verification

Development has included:

- Python syntax checks for key source files.
- Offline checks of generated-file validation and Gemini model-ID restrictions.
- Manual tests of plan approval, code generation, ZIP export, and chat restoration.
- Manual execution of generated sample expense-tracker applications, including persistence of saved entries.
- Checks that separate conversations retain independent project plans and generated files.

These checks are **not** a comprehensive automated end-to-end test suite. Run and review every downloaded project independently before relying on it.

## Current limitations

- **Local-first and single-user:** Project and conversation data is stored as local, unencrypted JSON. It is not intended for multi-user hosting or storing confidential data.
- **No automatic runtime verification:** Static checks cannot establish correctness, security, dependency compatibility, or successful execution.
- **API access required:** Planning and code generation need an accessible Gemini model and may be subject to API limits or charges.
- **Generation scope:** One request supports at most 10 planned files. Larger projects should be split into stages.
- **No built-in deployment:** Generated projects are exported for the user to run, test, and deploy separately.

## Privacy and security

The `.gitignore` excludes local project state, virtual environments, `.env` files, and Streamlit secrets. Before publishing, inspect staged files with `git status` and verify that no credentials or private content are included. Ignoring a file does not remove it from Git history if it was previously committed.

## Roadmap

- Expand automated regression tests.
- Improve chat naming and project management UX.
- Improve guidance and diagnostics for generated-app runtime testing.
- Add screenshots and a short product demonstration.

---

**Incepta AI v0.1.0** is a learning and portfolio project. AI-generated plans and code require human review.
