"""Curated, non-credential learning actions for canonical SmartHire skills.

These actions describe practice only. They never imply that the candidate
already has the skill or name a specific course/provider as verified.
"""

from __future__ import annotations


SKILL_LEARNING_RECOMMENDATIONS: dict[str, tuple[str, ...]] = {
    "Python": ("Study the language fundamentals and build a small program that solves a concrete problem.",),
    "Java": ("Practice core language concepts by building and testing a small application.",),
    "JavaScript": ("Practice modern language fundamentals and build a small interactive application.",),
    "TypeScript": ("Learn the type system by adding types to a small JavaScript application.",),
    "SQL": ("Practice querying and updating a sample relational dataset, including joins and constraints.",),
    "C++": ("Practice language fundamentals and memory-safe program design with small exercises.",),
    "C#": ("Build a small application to practice the language and its standard libraries.",),
    ".NET": ("Build and test a small application using the .NET platform and its standard tooling.",),
    "CI/CD": ("Create a practice pipeline that runs checks and builds a project after a change.",),
    "Go": ("Build a small Go program and practice packages, error handling, and tests.",),
    "Rust": ("Practice ownership and error handling by building a small command-line program.",),
    "PHP": ("Build a small PHP application and practice input validation and testing.",),
    "Ruby": ("Build a small Ruby program and practice readable code and automated tests.",),
    "Swift": ("Build a small Swift application and practice the language's type and error systems.",),
    "Kotlin": ("Build a small Kotlin application and practice null safety and automated tests.",),
    "HTML": ("Create an accessible page with semantic HTML and validate its structure.",),
    "CSS": ("Build a responsive page and practice layout, spacing, and accessible states.",),
    "React": ("Build a small component-based interface and practice state and interaction testing.",),
    "Angular": ("Build a small component-based application and practice data flow and testing.",),
    "Vue.js": ("Build a small component-based interface and practice reactive state and testing.",),
    "Node.js": ("Build a small server-side application and practice input validation and tests.",),
    "FastAPI": ("Build a small typed API and practice request validation and endpoint tests.",),
    "Django": ("Build a small web application and practice its data and request handling patterns.",),
    "Flask": ("Build a small web application and practice route validation and tests.",),
    "Spring Boot": ("Build a small service and practice request validation and automated tests.",),
    "SQLAlchemy": ("Build a small data-backed feature and practice mappings and transaction handling.",),
    "MySQL": ("Practice schema design and queries using a small relational dataset.",),
    "PostgreSQL": ("Practice schema design and queries using a small relational dataset.",),
    "MongoDB": ("Model a small document dataset and practice queries and validation.",),
    "Redis": ("Build a small practice feature that uses Redis and document its data lifecycle.",),
    "Docker": ("Containerize a small application and practice building and running it locally.",),
    "Kubernetes": ("Deploy a small practice workload and learn its configuration and health checks.",),
    "AWS": ("Study one AWS service relevant to the role and complete a small controlled practice task.",),
    "Azure": ("Study one Azure service relevant to the role and complete a small controlled practice task.",),
    "Google Cloud": ("Study one Google Cloud service relevant to the role and complete a small practice task.",),
    "Git": ("Practice branches, commits, and conflict resolution in a small project repository.",),
    "Linux": ("Practice shell navigation, permissions, and process inspection in a local environment.",),
    "Pytest": ("Write unit and parameterized tests for a small Python feature.",),
    "Pandas": ("Analyze a small public or synthetic dataset and document the transformations you perform.",),
    "TensorFlow": ("Complete a small learning exercise and document the model workflow you actually run.",),
    "PyTorch": ("Complete a small learning exercise and document the model workflow you actually run.",),
}


def recommendations_for(skill_name: str) -> tuple[str, ...]:
    """Return curated learning actions, with a safe generic fallback."""
    return SKILL_LEARNING_RECOMMENDATIONS.get(
        skill_name,
        (f"Review the {skill_name} requirements for this role and practice them in a small, verifiable exercise.",),
    )
