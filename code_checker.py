
# ==========================================
# INCEPTA AI - STATIC PROJECT CODE CHECKER
# ==========================================

"""Inspect generated files without importing or executing their code.

These are best-effort checks. Passing them does not prove that a project
will run correctly, that dependencies exist, or that the code is safe.
"""

import ast
import re
import sys
from pathlib import PurePosixPath


# Import names sometimes differ from their pip package names.
# This list is intentionally small: unknown imports are flagged for review,
# not incorrectly classified as definitely missing.
PACKAGE_FOR_IMPORT = {
    "streamlit": "streamlit",
    "pandas": "pandas",
    "numpy": "numpy",
    "google.genai": "google-genai",
    "google.generativeai": "google-generativeai",
    "dotenv": "python-dotenv",
    "PIL": "Pillow",
    "cv2": "opencv-python",
    "sklearn": "scikit-learn",
    "bs4": "beautifulsoup4",
    "yaml": "PyYAML",
    "fitz": "PyMuPDF",
    "pymupdf": "PyMuPDF",
    "PyPDF2": "PyPDF2",
    "pypdf": "pypdf",
    "pdfplumber": "pdfplumber",
    "chromadb": "chromadb",
    "sentence_transformers": "sentence-transformers",
    "faiss": "faiss-cpu",
    "torch": "torch",
    "transformers": "transformers",
    "fastapi": "fastapi",
    "uvicorn": "uvicorn",
    "flask": "flask",
    "sqlalchemy": "sqlalchemy",
    "pydantic": "pydantic",
    "requests": "requests",
    "httpx": "httpx",
    "matplotlib": "matplotlib",
    "plotly": "plotly",
    "scipy": "scipy",
    "pytest": "pytest",
    "gradio": "gradio",
    "langchain": "langchain",
    "tiktoken": "tiktoken",
    "tqdm": "tqdm",
    "openai": "openai",
    "ollama": "ollama",
    "dateutil": "python-dateutil",
    "jwt": "PyJWT",
}

STANDARD_LIBRARY = set(getattr(sys, "stdlib_module_names", ()))
STANDARD_LIBRARY.update(sys.builtin_module_names)
STANDARD_LIBRARY.add("__future__")


def normalize_package(name):
    """Normalize pip names for case-insensitive comparison."""
    return re.sub(r"[-_.]+", "-", name).lower()


def read_requirements(files):
    """Read direct package declarations from generated requirements.txt."""
    packages = set()
    manifests = [
        file for file in files
        if isinstance(file, dict)
        and isinstance(file.get("path"), str)
        and PurePosixPath(file["path"].replace("\\", "/")).name.lower()
        == "requirements.txt"
    ]

    for manifest in manifests:
        content = manifest.get("content", "")
        if not isinstance(content, str):
            continue

        for line in content.splitlines():
            line = line.strip()

            if not line or line.startswith(("#", "-", "git+")):
                continue

            if "://" in line:
                continue

            match = re.match(
                r"([A-Za-z0-9][A-Za-z0-9_.-]*)",
                line,
            )

            if match:
                packages.add(
                    normalize_package(match.group(1))
                )

    return packages, bool(manifests)


def local_python_modules(files):
    """List module names supplied by the generated project itself."""
    modules = set()

    for file in files:
        if not isinstance(file, dict):
            continue

        filename = file.get("path", "")

        if (
            not isinstance(filename, str)
            or not filename.lower().endswith(".py")
        ):
            continue

        path = PurePosixPath(
            filename.replace("\\", "/")
        )

        parts = list(path.parts)
        parts[-1] = parts[-1][:-3]

        if parts[-1] == "__init__":
            parts.pop()

        if parts:
            modules.add(".".join(parts))

    return modules


def imported_modules(tree):
    """Return absolute imports and simple relative-import references."""
    imports = set()
    relative_imports = []

    for node in ast.walk(tree):

        if isinstance(node, ast.Import):
            imports.update(
                alias.name for alias in node.names
            )

        elif isinstance(node, ast.ImportFrom):

            if node.level:
                relative_imports.append(node)

            elif node.module:

                if node.module == "google" and any(
                    alias.name == "genai"
                    for alias in node.names
                ):
                    imports.add("google.genai")

                else:
                    imports.add(node.module)

    return imports, relative_imports


def is_placeholder_function(node):
    """Detect obviously unimplemented function bodies without running them."""

    if not isinstance(
        node,
        (ast.FunctionDef, ast.AsyncFunctionDef),
    ):
        return False

    body = list(node.body)

    # Ignore an optional function docstring.
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body.pop(0)

    if len(body) != 1:
        return False

    only = body[0]

    if isinstance(only, ast.Pass):
        return True

    if (
        isinstance(only, ast.Expr)
        and isinstance(only.value, ast.Constant)
    ):
        return only.value.value is Ellipsis

    if isinstance(only, ast.Raise) and only.exc is not None:

        exc = only.exc

        if isinstance(exc, ast.Call):
            exc = exc.func

        return (
            isinstance(exc, ast.Name)
            and exc.id == "NotImplementedError"
        )

    return False


def check_generated_code(generated_project):
    """Inspect generated files without executing them.

    Return statuses:
        passed  - No issues found by these static checks.
        warning - Potential issue requiring review.
        failed  - Confirmed syntax or file-content problem.
        skipped - Not a Python file.
    """

    if not isinstance(generated_project, dict):
        return [{
            "file": "(project)",
            "status": "failed",
            "message": "Generated project must be a dictionary.",
        }]

    files = generated_project.get("files", [])

    if not isinstance(files, list) or not files:
        return [{
            "file": "(project)",
            "status": "failed",
            "message": "No generated files were provided.",
        }]

    results = []

    packages, has_requirements = read_requirements(files)

    local_modules = local_python_modules(files)

    local_roots = {
        module.split(".")[0]
        for module in local_modules
    }

    for file in files:

        if not isinstance(file, dict):
            results.append({
                "file": "(unknown)",
                "status": "failed",
                "message": "Invalid generated file entry.",
            })
            continue

        filename = file.get("path", "(unnamed)")
        content = file.get("content", "")

        if not isinstance(filename, str):
            filename = "(unnamed)"

        # Check for missing or empty content.
        if not isinstance(content, str) or not content.strip():
            results.append({
                "file": filename,
                "status": "failed",
                "message": "File is empty or contains invalid content.",
            })
            continue

        # Only Python files can be parsed by the AST checker.
        if not filename.lower().endswith(".py"):
            results.append({
                "file": filename,
                "status": "skipped",
                "message": (
                    "Not a Python file; content was not executed."
                ),
            })
            continue

        # ==================================
        # 1. CHECK PYTHON SYNTAX
        # ==================================

        try:
            tree = ast.parse(
                content,
                filename=filename,
            )

        except SyntaxError as error:
            results.append({
                "file": filename,
                "status": "failed",
                "message": (
                    f"Syntax error on line {error.lineno}: "
                    f"{error.msg}"
                ),
            })
            continue

        warnings = []

        # ==================================
        # 2. CHECK IMPORTS AND DEPENDENCIES
        # ==================================

        imports, relative_imports = imported_modules(tree)

        for module in sorted(imports):

            root = module.split(".")[0]

            # Standard Python modules need no pip package.
            if root in STANDARD_LIBRARY:
                continue

            # A module may be supplied by the generated project.
            if module in local_modules:
                continue

            if root in local_roots:
                # Local packages may export symbols via __init__.py.
                # These cannot always be resolved statically.
                continue

            package = PACKAGE_FOR_IMPORT.get(module)

            if package is None:
                package = PACKAGE_FOR_IMPORT.get(root)

            if package is None:
                package = root

                if (
                    not has_requirements
                    or normalize_package(package) not in packages
                ):
                    warnings.append(
                        f"Import '{module}' is not a local module "
                        "or known standard-library module; "
                        "verify its dependency."
                    )

                continue

            if not has_requirements:
                warnings.append(
                    f"Import '{module}' may need '{package}', "
                    "but requirements.txt is missing."
                )

            elif normalize_package(package) not in packages:
                warnings.append(
                    f"Import '{module}' may require '{package}' "
                    "in requirements.txt."
                )

        # ==================================
        # 3. CHECK RELATIVE IMPORTS
        # ==================================

        for node in relative_imports:

            path = PurePosixPath(
                filename.replace("\\", "/")
            )

            parents = list(path.parts[:-1])

            if node.level > len(parents):
                warnings.append(
                    f"Relative import on line {node.lineno} "
                    "may fail outside a Python package."
                )
                continue

            base = parents[
                :len(parents) - node.level + 1
            ]

            if node.module:
                base.extend(node.module.split("."))

            candidate = ".".join(base)

            if candidate and candidate not in local_modules:

                if node.module or not any(
                    ".".join(base + [alias.name]) in local_modules
                    for alias in node.names
                ):
                    warnings.append(
                        f"Relative import on line {node.lineno} "
                        f"references '{candidate or '.'}', "
                        "which was not found among the "
                        "generated modules."
                    )

        # ==================================
        # 4. CHECK UNIMPLEMENTED FUNCTIONS
        # ==================================

        placeholders = sorted({
            node.name
            for node in ast.walk(tree)
            if is_placeholder_function(node)
        })

        if placeholders:
            warnings.append(
                "Possibly unfinished function(s): "
                + ", ".join(placeholders)
                + "."
            )

        # ==================================
        # 5. CHECK TODO / FIXME COMMENTS
        # ==================================

        if re.search(
            r"(?im)^\s*#\s*(TODO|FIXME)\b",
            content,
        ):
            warnings.append(
                "Contains TODO/FIXME comments; "
                "review for unfinished work."
            )

        # ==================================
        # 6. REPORT RESULTS
        # ==================================

        if warnings:

            results.append({
                "file": filename,
                "status": "warning",
                "message": (
                    "Python syntax is valid. Possible issues: "
                    + " ".join(dict.fromkeys(warnings))
                ),
            })

        else:

            results.append({
                "file": filename,
                "status": "passed",
                "message": (
                    "Python syntax is valid; "
                    "no issues found by static checks."
                ),
            })

    return results


# ==========================================
# LOCAL TESTS
# GENERATED CODE IS NEVER EXECUTED
# ==========================================

if __name__ == "__main__":

    valid_project = {
        "files": [
            {
                "path": "app.py",
                "content": (
                    "import streamlit as st\n"
                    "import database\n"
                ),
            },
            {
                "path": "database.py",
                "content": "import sqlite3\n",
            },
            {
                "path": "requirements.txt",
                "content": "streamlit\n",
            },
        ]
    }

    invalid_project = {
        "files": [
            {
                "path": "broken.py",
                "content": "print('Missing bracket'",
            }
        ]
    }

    missing_dependency_project = {
        "files": [
            {
                "path": "app.py",
                "content": "import pandas\n",
            },
            {
                "path": "requirements.txt",
                "content": "streamlit\n",
            },
        ]
    }

    unfinished_project = {
        "files": [
            {
                "path": "app.py",
                "content": (
                    "def build():\n"
                    "    pass\n"
                ),
            },
        ]
    }

    assert (
        check_generated_code(valid_project)[0]["status"]
        == "passed"
    )

    assert (
        check_generated_code(invalid_project)[0]["status"]
        == "failed"
    )

    assert (
        check_generated_code(
            missing_dependency_project
        )[0]["status"]
        == "warning"
    )

    assert (
        check_generated_code(
            unfinished_project
        )[0]["status"]
        == "warning"
    )

    print("All static code checker tests passed!")


# ==========================================
# END OF CODE CHECKER
# ==========================================
