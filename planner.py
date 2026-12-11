
# ==========================================
# INCEPTA AI - PROJECT PLANNER
# ==========================================

import json


# Create a structured project brief.
def create_project_brief(idea, experience, budget, deadline):

    # Remove unnecessary spaces from the idea.
    idea = idea.strip()

    # Validate user inputs.
    if not idea:
        raise ValueError("Project idea cannot be empty.")

    if experience not in ["Beginner", "Intermediate", "Advanced"]:
        raise ValueError("Invalid experience level.")

    if budget < 0:
        raise ValueError("Budget cannot be negative.")

    if deadline < 1:
        raise ValueError("Deadline must be at least one day.")

    # Store the project information.
    project_brief = {
        "project_idea": idea,
        "experience_level": experience,
        "budget_inr": budget,
        "deadline_days": deadline,
        "research_status": "Not started",
        "planning_status": "Pending"
    }

    # Create a list for project constraints.
    constraints = []

    # Check budget constraints.
    if budget == 0:
        constraints.append(
            "Use free tools. Verify API and hosting limits."
        )

    # Check deadline constraints.
    if deadline <= 7:
        constraints.append(
            "Short deadline: Focus on a small MVP."
        )

    # Add constraints to the project brief.
    project_brief["constraints"] = constraints

    # Return the completed project brief.
    return project_brief






# ==========================================
# INCEPTA AI - IDEA ANALYZER
# ==========================================

def analyze_project_idea(
    brief,
    intended_users="",
    main_feature="",
    success_criteria=""
):

    # Remove extra spaces from user inputs.
    intended_users = intended_users.strip()
    main_feature = main_feature.strip()
    success_criteria = success_criteria.strip()

    # Store information already provided.
    known_information = {
        "idea": brief["project_idea"],
        "experience": brief["experience_level"],
        "budget_inr": brief["budget_inr"],
        "deadline_days": brief["deadline_days"],
        "intended_users": intended_users or "Not specified",
        "main_feature": main_feature or "Not specified",
        "success_criteria": success_criteria or "Not specified"
    }

    # Store questions about missing information.
    questions = []

    if not intended_users:
        questions.append(
            "Who are the intended users?"
        )

    if not main_feature:
        questions.append(
            "What is the single most important feature?"
        )

    if not success_criteria:
        questions.append(
            "How will you know the project is successful?"
        )

    # Prepare the structured analysis.
    analysis = {
        "known_information": known_information,
        "planning_constraints": brief["constraints"],
        "questions_to_confirm": questions,
        "analysis_status": "Initial review completed",
        "research_verified": False
    }

    return analysis



# ==========================================
# INCEPTA AI - MVP PLANNER
# ==========================================

def create_mvp_plan(brief, analysis):

    # Check whether important information is missing.
    missing_questions = analysis["questions_to_confirm"]

    if missing_questions:
        return {
            "status": "Needs clarification",
            "questions": missing_questions
        }

    # Read the information collected by our analyzer.
    info = analysis["known_information"]

    # Create a small project-specific plan.
    plan = {
        "status": "Draft - not research verified",
        "project": brief["project_idea"],
        "target_users": info["intended_users"],
        "mvp_feature": info["main_feature"],
        "success_test": info["success_criteria"],
        "budget_inr": brief["budget_inr"],
        "deadline_days": brief["deadline_days"],
        "constraints": brief["constraints"],
        
        "steps": [
            {
                "task": "Define MVP behavior",
                "deliverable": (
                    f"Describe how {info['intended_users']} "
                    f"will use {info['main_feature']}."
                ),
                "test": (
                    "Check that the description includes "
                    "the user, their action, and expected result."
                )
            },
            {
                "task": "Build the MVP prototype",
                "deliverable": (
                    f"A basic working prototype of "
                    f"{info['main_feature']}."
                ),
                "test": (
                    "Run the feature with a sample input "
                    "and record the actual output."
                )
            },
            {
                "task": "Evaluate project success",
                "deliverable": (
                    f"Test results for: "
                    f"{info['success_criteria']}."
                ),
                "test": (
                    "Record test inputs, expected results, "
                    "actual results, and pass/fail status."
                )
            },
            {
                "task": "Document the project",
                "deliverable": (
                    "A README containing setup instructions, "
                    "features, results, and limitations."
                ),
                "test": (
                    "Check the instructions against "
                    "the actual working application."
                )
            }
        ]

    }

    return plan





# ==========================================
# INCEPTA AI - AI PROMPT BUILDER
# ==========================================

def create_ai_planning_prompt(brief, analysis, mvp_plan):

    # Combine our existing planning results.
    project_data = {
        "project_brief": brief,
        "idea_analysis": analysis,
        "mvp_plan": mvp_plan
    }

    # Convert the project data into readable text.
    project_context = json.dumps(
        project_data,
        indent=2,
        ensure_ascii=False
    )

    # Prepare instructions for Gemini.
    prompt = f"""
You are Incepta AI, a project planning assistant.

Use the following project information:

{project_context}

Your responsibilities:

1. Understand the project requirements.
2. Identify the problem and intended users.
3. Suggest three practical MVP features.
4. Recommend a simple technology stack.
5. Explain technical risks and limitations.
6. Evaluate the proposed deadline.
7. Consider the user's available budget.
8. Improve the existing development plan.

Important rules:

- Respect the user's experience level.

- Do not default to no-code or low-code tools just because the user is a beginner.
- Prefer simple Python-based solutions when appropriate.
- Do not introduce extra frameworks or platforms without explaining why they are necessary.
- Preserve the user's requested main feature. Do not silently replace an AI feature with a non-AI feature.
- If the user's requirements are unrealistic, explain the problem and propose a clearly labeled alternative.
- Never claim a technology stack is completely free unless its costs and limits have been verified.
- Do not invent facts about hosting, APIs, or compatibility.
- Clearly distinguish verified facts from AI-generated suggestions.
- Do not ask questions that the user has already answered.

- Prefer free tools when the budget is zero.
- Do not invent research sources or prices.
- Label unverified recommendations clearly.
- Do not claim to have executed or tested code.
- Do not repeat questions already answered.
- Keep the plan realistic and beginner-friendly.

Return a clear project analysis with headings.
"""

    return prompt






# Run this test only when executing planner.py directly.
if __name__ == "__main__":

    result = create_project_brief(
        idea="I want to build an AI chatbot",
        experience="Beginner",
        budget=0,
        deadline=7
    )

    print(json.dumps(result, indent=4))
