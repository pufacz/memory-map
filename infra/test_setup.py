import json
from pathlib import Path

import pytest
import setup

GOOD = "11111111-2222-3333-4444-555555555555"
OUTPUTS = {
    "apiUrl": {"value": "https://api.test"},
    "callbackUrl": {"value": "https://api.test/auth/callback"},
    "deployClientId": {"value": "client"},
    "tenantId": {"value": "tenant"},
}
READING = {"show", "list", "exists", "what-if"}


class Az:
    """Records every az call. Secrets are read from the parameter file it gets."""

    def __init__(self):
        self.calls, self.parameters, self.files = [], {}, []
        self.name, self.id, self.group = "Azure subscription", GOOD, True
        self.fail = None

    def __call__(self, *args):
        self.calls.append(args)
        if self.fail and self.fail in args:
            raise setup.Stop("az failed")
        for value in args:
            if str(value).startswith("@"):
                self.files.append(Path(value[1:]))
                self.parameters = json.loads(self.files[-1].read_text())["parameters"]
        if args[:2] == ("account", "show"):
            return {"id": self.id, "name": self.name, "state": "Enabled"}
        if args[:2] == ("group", "exists"):
            return self.group
        if args[:2] == ("provider", "show"):
            return {"registrationState": "Registered"}
        if "budgets" in str(args):
            return {
                "value": [
                    {
                        "name": "memory-map",
                        "properties": {
                            "timePeriod": {"startDate": "2026-12-01T00:00:00Z"}
                        },
                    }
                ]
            }
        if args[:3] == ("deployment", "group", "create"):
            return {"properties": {"outputs": OUTPUTS}}
        return {}

    @property
    def names(self):
        return [" ".join(map(str, call)) for call in self.calls]


@pytest.fixture()
def az(monkeypatch):
    az = Az()
    monkeypatch.setattr(setup, "az", az)
    monkeypatch.setenv("MEMORY_AZURE_SUBSCRIPTION", GOOD)
    monkeypatch.setattr(setup, "load_dotenv", lambda path: None)
    monkeypatch.setattr("builtins.input", lambda text: "client-id")
    monkeypatch.setattr(setup, "getpass", lambda text: "top-secret")
    return az


ALL = [
    ["plan"],
    ["base"],
    ["app", "--commit", "a" * 40],
    ["stop"],
    ["start"],
    ["remove"],
]


@pytest.mark.parametrize("command", ALL)
@pytest.mark.parametrize("problem", ["missing", "other", "epam", "short"])
def test_wrong_subscription_stops_everything(az, monkeypatch, capsys, command, problem):
    if problem == "missing":
        monkeypatch.delenv("MEMORY_AZURE_SUBSCRIPTION")
    elif problem == "short":
        monkeypatch.setenv("MEMORY_AZURE_SUBSCRIPTION", "abc")
    elif problem == "other":
        az.id = "99999999-2222-3333-4444-555555555555"
    else:
        az.name = "Epam Production"
    assert setup.main(command) == 1
    assert [call for call in az.calls if call[:2] != ("account", "show")] == []
    assert "FAIL" in capsys.readouterr().out


@pytest.mark.parametrize("command", ALL)
def test_every_call_names_the_subscription(az, monkeypatch, command):
    monkeypatch.setattr("builtins.input", lambda text: "rg-memory-map")
    assert setup.main(command) == 0
    assert len(az.calls) > 1
    for call in az.calls:
        if call[0] == "rest":
            assert GOOD in str(call)
        else:
            assert call[call.index("--subscription") + 1] == GOOD


@pytest.mark.parametrize("group", [True, False])
def test_plan_only_reads(az, group):
    az.group = group
    assert setup.main(["plan"]) == 0
    for call in az.calls:
        assert READING & set(call) or call[:3] == ("rest", "--method", "get"), call


def test_base_creates_everything_except_the_app(az, capsys):
    assert setup.main(["base"]) == 0
    assert "provider register --namespace Microsoft.App --wait" in az.names[1]
    create = next(name for name in az.names if name.startswith("group create"))
    assert "rg-memory-map" in create and "swedencentral" in create
    assert az.parameters["withApp"] == {"value": False}
    assert "https://api.test/auth/callback" in capsys.readouterr().out


def test_base_does_not_remove_a_running_app(az, capsys):
    """Deployments add and change, so a second base run must be harmless."""
    setup.main(["base"])
    deploy = next(
        call for call in az.calls if call[:3] == ("deployment", "group", "create")
    )
    assert deploy[deploy.index("--mode") + 1] == "Incremental"


def test_secrets_stay_out_of_commands_and_output(az, capsys):
    assert setup.main(["app", "--commit", "a" * 40]) == 0
    key = az.parameters["signingKey"]["value"]
    assert az.parameters["githubClientSecret"] == {"value": "top-secret"}
    assert az.parameters["githubClientId"] == {"value": "client-id"}
    assert len(key) >= 32
    assert az.parameters["image"]["value"].endswith(":" + "a" * 40)
    out = capsys.readouterr()
    for secret in ("top-secret", key):
        assert secret not in str(az.calls) + out.out + out.err
    assert az.files and not any(file.exists() for file in az.files)


def test_secret_file_is_deleted_after_a_failure(az):
    az.fail = "create"
    assert setup.main(["app", "--commit", "a" * 40]) == 1
    assert az.files == [] or not any(file.exists() for file in az.files)


@pytest.mark.parametrize("commit", ["main", "abc", "A" * 40, "a" * 40 + ";x"])
def test_app_needs_a_full_commit(az, commit):
    with pytest.raises(SystemExit):
        setup.main(["app", "--commit", commit])
    assert az.calls == []


def test_empty_secret_stops(az, monkeypatch):
    monkeypatch.setattr(setup, "getpass", lambda text: " ")
    assert setup.main(["app", "--commit", "a" * 40]) == 1
    assert not any("create" in call for call in az.calls)


def test_remove_needs_the_typed_name(az, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda text: "yes")
    assert setup.main(["remove"]) == 1
    assert not any("delete" in call for call in az.calls)
    monkeypatch.setattr("builtins.input", lambda text: "rg-memory-map")
    assert setup.main(["remove"]) == 0
    deleted = [call for call in az.calls if "delete" in call]
    assert len(deleted) == 1 and deleted[0][:4] == (
        "group",
        "delete",
        "--name",
        "rg-memory-map",
    )


@pytest.mark.parametrize("command", ["stop", "start"])
def test_stop_and_start(az, command):
    assert setup.main([command]) == 0
    call = az.calls[-1]
    assert call[:3] == ("rest", "--method", "post")
    assert (
        f"/resourceGroups/rg-memory-map/providers/Microsoft.App/containerApps/memory-map-api/{command}?"
        in str(call)
    )
