from pathlib import Path

import pytest
from job_match_agent.profile import Profile, ProfileError

from job_match_mcp.store import ProfileExistsError, ProfileStore, default_profile_path


@pytest.fixture
def store(tmp_path: Path) -> ProfileStore:
    return ProfileStore(tmp_path / "data" / "profile.json")


def test_default_path_follows_xdg_data_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert default_profile_path() == tmp_path / "xdg" / "job-match-mcp" / "profile.json"


@pytest.mark.parametrize("value", [None, "", "relative/data"])
def test_default_path_falls_back_to_local_share(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, value: str | None
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    if value is None:
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    else:
        monkeypatch.setenv("XDG_DATA_HOME", value)
    expected = tmp_path / ".local" / "share" / "job-match-mcp" / "profile.json"
    assert default_profile_path() == expected


def test_load_without_a_file_is_none(store: ProfileStore) -> None:
    assert store.load() is None
    assert not store.path.exists()


def test_save_then_load(store: ProfileStore, profile: Profile) -> None:
    store.save(profile, replace=False)
    assert store.path.is_file()
    assert store.load() == profile


def test_save_refuses_to_replace(store: ProfileStore, profile: Profile) -> None:
    store.save(profile, replace=False)
    before = store.path.read_bytes()
    other = profile.model_copy(update={"city": "Hamburg"})
    with pytest.raises(ProfileExistsError, match="a profile is saved already"):
        store.save(other, replace=False)
    assert store.path.read_bytes() == before


def test_save_with_replace(store: ProfileStore, profile: Profile) -> None:
    store.save(profile, replace=False)
    other = profile.model_copy(update={"city": "Hamburg"})
    store.save(other, replace=True)
    assert store.load() == other


def test_damaged_file_names_no_content(store: ProfileStore) -> None:
    store.path.parent.mkdir(parents=True)
    store.path.write_text('{"version": 1, "city": "SECRET-CITY"}', encoding="utf-8")
    with pytest.raises(ProfileError) as caught:
        store.load()
    message = str(caught.value)
    assert "SECRET-CITY" not in message
    assert "search_terms" in message
