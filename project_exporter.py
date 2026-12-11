
# ==========================================
# INCEPTA AI - PROJECT EXPORTER
# ==========================================

import io
import zipfile

from code_generator import (
    GeneratedProject,
    validate_generated_files,
)

from code_checker import check_generated_code


def create_project_zip(generated_project):

    # Check the generated project's structure.
    project = GeneratedProject.model_validate(
        generated_project
    )

    # Reject unsafe or duplicate file paths.
    validate_generated_files(project)

    # Check Python syntax before packaging files.
    results = check_generated_code(
        project.model_dump()
    )

    # Stop if any Python file has invalid syntax.
    for result in results:

        if result["status"] == "failed":
            raise ValueError(
                f"Cannot export {result['file']}: "
                f"{result['message']}"
            )

    # Create a ZIP file in memory.
    # No files are written to the computer.
    memory = io.BytesIO()

    with zipfile.ZipFile(
        memory,
        mode="w",
        compression=zipfile.ZIP_DEFLATED
    ) as archive:

        for file in project.files:

            # Standardize folder separators.
            filename = file.path.replace("\\", "/")

            # Add the generated file to the ZIP.
            archive.writestr(
                filename,
                file.content
            )

    # Return the ZIP as downloadable bytes.
    return memory.getvalue()


# ==========================================
# OFFLINE TEST
# ==========================================

if __name__ == "__main__":

    sample = {
        "files": [
            {
                "path": "main.py",
                "content": "print('Hello from Incepta!')",
                "explanation": "A simple starter application."
            }
        ],
        "instructions": ["Run python main.py"]
    }

    zip_data = create_project_zip(sample)

    # Inspect the ZIP without extracting or running code.
    with zipfile.ZipFile(io.BytesIO(zip_data)) as archive:
        print("ZIP contains:", archive.namelist())

    print("Project ZIP created successfully!")
