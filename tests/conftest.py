from pathlib import Path

import pytest
from job_match_agent.profile import Language, Profile, Role

BA_FIXTURES = Path(__file__).parent / "fixtures" / "ba"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def replay_folder(tmp_path: Path) -> Path:
    """A replay folder made of the recorded BA fixtures: the 27-job search
    and the details of 13645-283946-S."""
    folder = tmp_path / "replay"
    (folder / "details").mkdir(parents=True)
    (folder / "search.json").write_bytes(
        (BA_FIXTURES / "search_v6_arbeit.json").read_bytes()
    )
    (folder / "details" / "13645-283946-S.json").write_bytes(
        (BA_FIXTURES / "details_v4.json").read_bytes()
    )
    return folder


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
