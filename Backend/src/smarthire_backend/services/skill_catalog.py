"""Curated canonical skills and the surface forms accepted by extraction."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SkillDefinition:
    name: str
    aliases: tuple[str, ...] = ()


# Keep this catalog explicit and reviewable. Aliases map to one canonical row.
SKILL_CATALOG: tuple[SkillDefinition, ...] = (
    SkillDefinition("Python", ("python", "python 3")),
    SkillDefinition("Java", ("java", "core java")),
    SkillDefinition("JavaScript", ("javascript", "js", "ecmascript")),
    SkillDefinition("TypeScript", ("typescript", "ts")),
    SkillDefinition("SQL", ("sql", "structured query language")),
    SkillDefinition("C++", ("c++", "cpp")),
    SkillDefinition("C#", ("c#", "c sharp", "csharp")),
    SkillDefinition(".NET", (".net", "dotnet", ".net core", ".net framework")),
    SkillDefinition("CI/CD", ("ci/cd", "ci cd", "continuous integration", "continuous delivery")),
    SkillDefinition("Go", ("golang",)),
    SkillDefinition("Rust", ("rust",)),
    SkillDefinition("PHP", ("php",)),
    SkillDefinition("Ruby", ("ruby",)),
    SkillDefinition("Swift", ("swift",)),
    SkillDefinition("Kotlin", ("kotlin",)),
    SkillDefinition("HTML", ("html", "html5")),
    SkillDefinition("CSS", ("css", "css3")),
    SkillDefinition("React", ("react", "react.js", "reactjs")),
    SkillDefinition("Angular", ("angular", "angular.js", "angularjs")),
    SkillDefinition("Vue.js", ("vue", "vue.js", "vuejs")),
    SkillDefinition("Node.js", ("node", "node.js", "nodejs")),
    SkillDefinition("FastAPI", ("fastapi", "fast api")),
    SkillDefinition("Django", ("django",)),
    SkillDefinition("Flask", ("flask",)),
    SkillDefinition("Spring Boot", ("spring boot",)),
    SkillDefinition("SQLAlchemy", ("sqlalchemy", "sql alchemy")),
    SkillDefinition("MySQL", ("mysql", "my sql")),
    SkillDefinition("PostgreSQL", ("postgresql", "postgres", "postgre sql")),
    SkillDefinition("MongoDB", ("mongodb", "mongo db")),
    SkillDefinition("Redis", ("redis",)),
    SkillDefinition("Docker", ("docker",)),
    SkillDefinition("Kubernetes", ("kubernetes", "k8s")),
    SkillDefinition("AWS", ("aws", "amazon web services")),
    SkillDefinition("Azure", ("azure", "microsoft azure")),
    SkillDefinition("Google Cloud", ("google cloud", "gcp")),
    SkillDefinition("Git", ("git",)),
    SkillDefinition("Linux", ("linux",)),
    SkillDefinition("Pytest", ("pytest",)),
    SkillDefinition("Pandas", ("pandas",)),
    SkillDefinition("TensorFlow", ("tensorflow", "tensor flow")),
    SkillDefinition("PyTorch", ("pytorch", "py torch")),
)
