"""Settings for the public site. Without MEMORY_PUBLIC the app runs locally."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit


class SettingsError(Exception):
    """Names the setting, never its value."""


@dataclass(frozen=True)
class Settings:
    site_url: str
    api_url: str
    owner_id: int
    client_id: str
    storage_url: str
    client_secret: str = field(repr=False)
    signing_key: str = field(repr=False)

    @property
    def origin(self) -> str:
        parts = urlsplit(self.site_url)
        return f"{parts.scheme}://{parts.netloc}"


def load_settings(env: Mapping[str, str]) -> Settings | None:
    """Stop the start when anything is missing, so the API is never open by mistake."""
    public = env.get("MEMORY_PUBLIC", "").strip()
    if not public:
        return None
    if public != "1":
        raise SettingsError("MEMORY_PUBLIC must be 1 or empty")

    def read(name: str) -> str:
        value = env.get(name, "").strip()
        if not value:
            raise SettingsError(f"{name} is missing")
        return value

    def address(name: str) -> str:
        value = read(name)
        if not value.startswith("https://"):
            raise SettingsError(f"{name} must start with https")
        return value

    site_url = address("MEMORY_SITE_URL")
    if not site_url.endswith("/"):
        raise SettingsError("MEMORY_SITE_URL must end with a slash")
    api_url = address("MEMORY_API_URL")
    if api_url.endswith("/"):
        raise SettingsError("MEMORY_API_URL must not end with a slash")
    owner = read("MEMORY_OWNER_ID")
    if not owner.isdecimal() or int(owner) == 0:
        raise SettingsError("MEMORY_OWNER_ID must be the numeric GitHub ID")
    signing_key = read("MEMORY_SIGNING_KEY")
    if len(signing_key) < 32:
        raise SettingsError("MEMORY_SIGNING_KEY needs at least 32 characters")
    return Settings(
        site_url=site_url,
        api_url=api_url,
        owner_id=int(owner),
        client_id=read("MEMORY_GITHUB_CLIENT_ID"),
        client_secret=read("MEMORY_GITHUB_CLIENT_SECRET"),
        signing_key=signing_key,
        storage_url=address("MEMORY_STORAGE_URL"),
    )
