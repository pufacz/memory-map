# /// script
# requires-python = ">=3.12"
# dependencies = ["python-dotenv>=1,<2"]
# ///
"""Create, stop and remove the Azure parts of the public demo.

Run with: uv run infra/setup.py plan
"""

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from getpass import getpass
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
GROUP, REGION, APP = "rg-memory-map", "swedencentral", "memory-map-api"
IMAGE = "ghcr.io/pufacz/memory-map-api"
SETTING = "MEMORY_AZURE_SUBSCRIPTION"
API_VERSION = "2024-03-01"


class Stop(Exception):
    pass


def az(*args):
    """Run one az command and return its JSON answer."""
    default = r"C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd"
    program = shutil.which("az") or default
    result = subprocess.run(
        [program, *map(str, args), "--output", "json"],
        capture_output=True,
        encoding="utf-8",
    )
    if result.returncode:
        raise Stop(
            f"az {' '.join(map(str, args[:3]))} failed:\n{result.stderr.strip()}"
        )
    return json.loads(result.stdout) if result.stdout.strip() else {}


def subscription() -> str:
    """Return the approved subscription. Stop if anything about it looks wrong."""
    load_dotenv(HERE.parent / ".env")
    wanted = os.getenv(SETTING, "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", wanted):
        raise Stop(f"FAIL  Set {SETTING} in .env to your personal subscription ID")
    active = az("account", "show", "--subscription", wanted)
    if active["id"].lower() != wanted:
        raise Stop("FAIL  Azure answered with another subscription")
    if "epam" in active["name"].lower():
        raise Stop("FAIL  This is a company subscription. Use the personal one")
    print(f"PASS  Subscription: {active['name']}")
    return wanted


def resource(sub: str, path: str) -> str:
    return (
        f"https://management.azure.com/subscriptions/{sub}/resourceGroups/{GROUP}"
        f"/providers/{path}"
    )


def budget_start(sub: str) -> str:
    """Azure does not accept a new start date for an existing budget."""
    url = resource(sub, "Microsoft.Consumption/budgets?api-version=2023-11-01")
    for item in az("rest", "--method", "get", "--url", url).get("value", []):
        if item["name"] == "memory-map":
            return item["properties"]["timePeriod"]["startDate"][:10]
    return f"{datetime.now(UTC):%Y-%m-01}"


def deploy(sub: str, action: str, **values):
    """Pass values in a file, because command lines are visible to other programs."""
    values = {"budgetStart": budget_start(sub), **values}
    content = {
        "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#",
        "contentVersion": "1.0.0.0",
        "parameters": {name: {"value": value} for name, value in values.items()},
    }
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "parameters.json"
        file.write_text(json.dumps(content), encoding="utf-8")
        extra = ["--no-pretty-print"] if action == "what-if" else []
        return az(
            *("deployment", "group", action, "--subscription", sub),
            *("--resource-group", GROUP, "--name", "memory-map"),
            *("--mode", "Incremental", "--template-file", HERE / "main.bicep"),
            *("--parameters", f"@{file}", *extra),
        )


def plan(sub: str, args) -> None:
    state = az(
        "provider", "show", "--namespace", "Microsoft.App", "--subscription", sub
    )
    ready = state["registrationState"] == "Registered"
    print(
        f"{'PASS' if ready else 'TODO'}  Microsoft.App provider: {state['registrationState']}"
    )
    if not az("group", "exists", "--name", GROUP, "--subscription", sub):
        print(f"TODO  Group {GROUP} does not exist yet. 'base' creates it in {REGION}.")
        return
    print(f"PASS  Group {GROUP} exists. Changes that 'base' would make:")
    for change in deploy(sub, "what-if", withApp=False).get("changes", []):
        if change["changeType"] not in ("NoChange", "Ignore"):
            print(
                f"      {change['changeType']}  {change['resourceId'].split('/providers/')[-1]}"
            )


def base(sub: str, args) -> None:
    az(
        "provider",
        "register",
        "--namespace",
        "Microsoft.App",
        "--wait",
        "--subscription",
        sub,
    )
    az("group", "create", "--name", GROUP, "--location", REGION, "--subscription", sub)
    show(deploy(sub, "create", withApp=False))
    print(
        "Next: create the GitHub OAuth app with this callback address, then run 'app'."
    )


def app(sub: str, args) -> None:
    client = input("Client ID of the GitHub OAuth app: ").strip()
    secret = getpass("Client secret (not shown while you type): ").strip()
    if not (client and secret):
        raise Stop("FAIL  Both values are needed. Nothing was changed.")
    show(
        deploy(
            sub,
            "create",
            withApp=True,
            image=f"{IMAGE}:{args.commit}",
            githubClientId=client,
            githubClientSecret=secret,
            signingKey=secrets.token_urlsafe(48),
        )
    )


def show(answer) -> None:
    outputs = answer["properties"]["outputs"]
    print("Values for the GitHub repository variables and the OAuth app:")
    for name in ("apiUrl", "callbackUrl", "deployClientId", "tenantId"):
        print(f"  {name}: {outputs[name]['value']}")


def switch(sub: str, args) -> None:
    path = f"Microsoft.App/containerApps/{APP}/{args.command}?api-version={API_VERSION}"
    az("rest", "--method", "post", "--url", resource(sub, path))
    print(f"Azure accepted the request to {args.command} the API.")


def remove(sub: str, args) -> None:
    print(f"This deletes {GROUP} with every entry and photo of the public demo.")
    if input(f"Type {GROUP} to continue: ").strip() != GROUP:
        raise Stop("Nothing was deleted.")
    az("group", "delete", "--name", GROUP, "--yes", "--subscription", sub)
    print("Deleted.")


def full_commit(text: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{40}", text):
        raise argparse.ArgumentTypeError("use the full 40 character commit ID")
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, action, text in (
        ("plan", plan, "check and show, change nothing"),
        ("base", base, "create everything except the API"),
        ("app", app, "create or update the API"),
        ("stop", switch, "stop the API and its costs"),
        ("start", switch, "start the API again"),
        ("remove", remove, "delete everything"),
    ):
        command = commands.add_parser(name, help=text)
        command.set_defaults(action=action)
        if name == "app":
            command.add_argument("--commit", type=full_commit, required=True)
    args = parser.parse_args(argv)
    try:
        args.action(subscription(), args)
    except Stop as problem:
        print(problem)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
