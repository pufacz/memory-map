import pytest
from settings import SettingsError, load_settings

GOOD = {
    "MEMORY_PUBLIC": "1",
    "MEMORY_SITE_URL": "https://pufacz.github.io/memory-map/",
    "MEMORY_API_URL": "https://api.test",
    "MEMORY_OWNER_ID": "42",
    "MEMORY_GITHUB_CLIENT_ID": "client",
    "MEMORY_GITHUB_CLIENT_SECRET": "secret-value",
    "MEMORY_SIGNING_KEY": "k" * 40,
    "MEMORY_STORAGE_URL": "https://store.test/journal",
}


@pytest.mark.parametrize("env", [{}, {**GOOD, "MEMORY_PUBLIC": ""}])
def test_local_mode_needs_nothing(env):
    assert load_settings(env) is None


def test_public_settings():
    settings = load_settings(GOOD)
    assert settings.owner_id == 42 and settings.site_url.endswith("/memory-map/")
    assert settings.origin == "https://pufacz.github.io"


@pytest.mark.parametrize("name", [name for name in GOOD if name != "MEMORY_PUBLIC"])
@pytest.mark.parametrize("value", [None, "", "  "])
def test_missing_setting_stops_the_start(name, value):
    env = {**GOOD, name: value} if value is not None else dict(GOOD)
    if value is None:
        del env[name]
    with pytest.raises(SettingsError, match=name):
        load_settings(env)


@pytest.mark.parametrize(
    "name, value",
    [
        ("MEMORY_PUBLIC", "yes"),
        ("MEMORY_SITE_URL", "http://pufacz.github.io/memory-map/"),
        ("MEMORY_SITE_URL", "https://pufacz.github.io/memory-map"),
        ("MEMORY_API_URL", "http://api.test"),
        ("MEMORY_API_URL", "https://api.test/"),
        ("MEMORY_STORAGE_URL", "http://store.test/journal"),
        ("MEMORY_OWNER_ID", "pufacz"),
        ("MEMORY_OWNER_ID", "0"),
        ("MEMORY_SIGNING_KEY", "short-key"),
    ],
)
def test_wrong_setting_is_named_but_not_shown(name, value):
    with pytest.raises(SettingsError, match=name) as error:
        load_settings({**GOOD, name: value})
    assert value not in str(error.value).replace(name, "")


def test_secrets_are_not_printed():
    text = repr(load_settings(GOOD))
    assert "secret-value" not in text and "k" * 40 not in text
