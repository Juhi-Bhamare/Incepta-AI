
# ==========================================
# INCEPTA AI - PROJECT PLAN SCHEMA
# ==========================================

# Pydantic checks the structure of our data.
from pydantic import BaseModel, Field


# Define what every development task must contain.
class DevelopmentTask(BaseModel):

    title: str = Field(min_length=1)
    deliverable: str = Field(min_length=1)
    test: str = Field(min_length=1)


# Define the required structure of an AI project plan.
class ProjectPlan(BaseModel):

    problem: str = Field(min_length=1)
    intended_users: str = Field(min_length=1)
    main_feature: str = Field(min_length=1)

    technologies: list[str] = Field(min_length=1)
    project_files: list[str] = Field(min_length=1)

    tasks: list[DevelopmentTask] = Field(min_length=1)

    risks: list[str] = Field(min_length=1)

    unverified_claims: list[str] = Field(
        default_factory=list
    )


# Test our schema locally without Gemini.
if __name__ == "__main__":

    sample = ProjectPlan(
        problem="Students need quick academic answers",
        intended_users="College students",
        main_feature="Answer questions using AI",
        technologies=["Python", "google-genai"],
        project_files=["app.py", "requirements.txt"],
        tasks=[
            DevelopmentTask(
                title="Build chatbot",
                deliverable="Working chatbot prototype",
                test="Send a question and check the answer"
            )
        ],
        risks=["Gemini API may become unavailable"],
        unverified_claims=["Future API limits may change"]
    )

    print("Schema works:", sample.main_feature)
    print("Tasks:", len(sample.tasks))
