import pytest
from job_match_agent.profile import Language, Profile, Role


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def profile() -> Profile:
    """A fictional job seeker, Alex Muster. Never a real profile."""
    return Profile(
        version=1,
        search_terms=("Softwareentwickler", "Python Entwickler", "Software Developer"),
        city="Kiel",
        radius_km=25,
        skills=("Python", "SQL", "Docker", "Projektmanagement"),
        roles=(
            Role(title="Softwareentwickler", start_year=2020, end_year=None),
            Role(title="Werkstudent IT", start_year=2018, end_year=2020),
        ),
        education=("B.Sc. Informatik",),
        languages=(
            Language(language="Deutsch", level="Muttersprache"),
            Language(language="Englisch", level="C1"),
        ),
    )
