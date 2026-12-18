"""Where the profile lives, and loading and saving it there."""

import os
from dataclasses import dataclass
from pathlib import Path

from job_match_agent.profile import Profile, ProfileError, load_profile, save_profile

APP_DIR = "job-match-mcp"
PROFILE_FILE = "profile.json"


class ProfileExistsError(ProfileError):
    """Saving would replace a profile, and replacing was not asked for."""


def default_profile_path() -> Path:
    """``$XDG_DATA_HOME/job-match-mcp/profile.json``, or the same under
    ``~/.local/share`` when XDG_DATA_HOME is unset, empty or relative (the XDG
    spec says to ignore a relative value)."""
    xdg = os.environ.get("XDG_DATA_HOME", "")
    base = Path(xdg) if xdg and Path(xdg).is_absolute() else _home_data()
    return base / APP_DIR / PROFILE_FILE


def _home_data() -> Path:
    return Path.home() / ".local" / "share"


@dataclass(frozen=True)
class ProfileStore:
    """The saved profile at ``path``. Tests pass a path under ``tmp_path``."""

    path: Path

    def load(self) -> Profile | None:
        """The saved profile, or None when none is saved yet. A damaged file
        raises ``ProfileError``, whose message names no file content."""
        if not self.path.exists():
            return None
        return load_profile(self.path)

    def save(self, profile: Profile, *, replace: bool) -> None:
        """Writes ``profile``. Without ``replace`` an existing profile is never
        replaced: it raises ``ProfileExistsError``. Writing goes through
        job_match_agent's ``save_profile`` (temporary file, then replace)."""
        if not replace and self.path.exists():
            raise ProfileExistsError(f"{self.path}: a profile is saved already")
        save_profile(profile, self.path, force=replace)
