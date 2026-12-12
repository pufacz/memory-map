"""Versioned bootstrap. The consumer copy supports offline check and report."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

VERSION = "v1.0"
MANIFEST = ".golden-path.json"
HERE = Path(__file__).resolve()
ASSETS = HERE.parent / "templates"
if not ASSETS.is_dir() and HERE.name == "cli.py":
    ASSETS = HERE.parents[3] / "templates"
CHECKER = "scripts/gp.py"


def areas_from(value):
    areas = {}
    for pair in value.split(","):
        if not re.fullmatch(r"[a-z][a-z0-9-]*:(ts|python)", pair):
            raise ValueError(f"Invalid area {pair!r}")
        name, stack = pair.split(":")
        if name in areas:
            raise ValueError(f"Duplicate area {name}")
        areas[name] = stack
    return areas


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def safe(root, name):
    path = root / name
    if (
        not path.resolve().is_relative_to(root)
        or path.is_symlink()
        or path.resolve() != path
    ):
        raise ValueError(f"Unsafe destination {name}")
    return path


def render(areas, owner):
    if HERE.name != "cli.py" or not (ASSETS / "common").is_dir():
        raise ValueError("Use the distribution CLI for init and upgrade")
    if not re.fullmatch(r"@[a-zA-Z0-9-]+(?:/[a-zA-Z0-9-]+)?", owner):
        raise ValueError("Expected @login or @org/team")
    fixed, overlays = {CHECKER: HERE.read_bytes()}, {}
    commands = {"python": "uv run pytest", "ts": "npm run check"}
    stack = "\n".join(
        f"- {name} ({kind}) runs `{commands[kind]}` in its directory."
        for name, kind in sorted(areas.items())
    )

    def copy_templates(source, dest, area=""):
        for path in sorted(source.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                relative = path.relative_to(source).as_posix().replace("__area__", area)
                text = path.read_text(encoding="utf-8").replace("{{stack}}", stack)
                dest[relative] = (
                    text.replace("{{area}}", area)
                    .replace("{{version}}", VERSION)
                    .encode()
                )

    copy_templates(ASSETS / "common", fixed)
    owners = []
    for area, kind in areas.items():
        source = ASSETS / "overlay-skeleton" / area
        copy_templates(source if source.exists() else ASSETS / kind, overlays, area)
        owners += [
            f"/{area}/ {owner}",
            f"/.github/instructions/team/{area}.instructions.md {owner}",
            f"/.github/skills/team-{area}-*/ {owner}",
        ]
    overlays["CODEOWNERS"] = ("\n".join(owners) + "\n").encode()
    return fixed, overlays


def overlay_paths(areas):
    paths = ["CODEOWNERS"]
    for area in areas:
        paths.extend(
            [
                f"{area}/AGENTS.md",
                f".github/instructions/team/{area}.instructions.md",
                f".github/skills/team-{area}-*/**",
            ]
        )
    return paths


def apply(root, areas, owner, previous=None):
    fixed, overlays = render(areas, owner)
    safe(root, MANIFEST)
    for name in [*fixed, *overlays]:
        path = safe(root, name)
        if path.exists() and not path.is_file():
            raise ValueError(f"Destination is not a file {name}")
        if (
            path.exists()
            and name in fixed
            and name not in (previous or {}).get("fixed", {})
            and digest(path.read_bytes()) != digest(fixed[name])
        ):
            raise ValueError(f"Review existing file before adoption {name}")
    changed = []
    for name, data in {**overlays, **fixed}.items():
        path = root / name
        if path.exists() and (
            name in overlays or digest(path.read_bytes()) == digest(data)
        ):
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        changed.append(name)
    manifest = dict(
        version=VERSION,
        areas=areas,
        owner=owner,
        overlays=overlay_paths(areas),
        fixed={name: digest(data) for name, data in fixed.items()},
    )
    (root / MANIFEST).write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        f"Golden path {VERSION} - {len(changed)} files written - existing overlays preserved"
    )
    for name in changed:
        print(f"- {name}")


def lint(root, instructions):
    issues, seen = [], {}
    for name in sorted(instructions):
        for line in (root / name).read_text(encoding="utf-8").splitlines():
            match = re.match(
                r"^[-*]\s+(never|must not|do not|always|must|allow|deny)\s+(.+)",
                line.lower(),
            )
            if not match:
                continue
            verb, rule = match.groups()
            rule = " ".join(rule.rstrip(".!").split())
            positive = verb in ("must", "always", "allow")
            if rule in seen:
                other, source = seen[rule]
                kind = "duplicate" if positive == other else "contradiction"
                issues.append(f"{kind}: {source} and {name} ({rule})")
            seen[rule] = positive, name
    return issues


def report(root, state):
    drift = []
    areas = areas_from(
        ",".join(f"{key}:{value}" for key, value in state["areas"].items())
    )
    if state["version"] != VERSION:
        drift.append(f"outdated: {state['version']} (expected {VERSION})")
    if sorted(state["overlays"]) != sorted(overlay_paths(areas)):
        drift.append("modified overlay policy")
    expected = state["fixed"]
    if HERE.name == "cli.py" and state["version"] == VERSION:
        canonical, _ = render(areas, state["owner"])
        expected = {key: digest(value) for key, value in canonical.items()}
        if expected != state["fixed"]:
            drift.append("manifest differs from distribution")
    if CHECKER not in expected or ".github/copilot-instructions.md" not in expected:
        drift.append("incomplete manifest")
    for name, checksum in expected.items():
        path = safe(root, name)
        if not path.is_file():
            drift.append(f"missing: {name}")
        elif digest(path.read_bytes()) != checksum:
            drift.append(f"modified: {name}")

    files = set()
    for folder in (
        "instructions",
        "agents",
        "skills",
        "prompts",
        "hooks",
        "ISSUE_TEMPLATE",
    ):
        for file in (root / ".github" / folder).rglob("*"):
            name = file.relative_to(root).as_posix()
            if (
                file.is_file()
                and not name.startswith(".github/hooks/logs/")
                and "__pycache__" not in file.parts
            ):
                files.add(name)
    for file in [root / "CODEOWNERS", root / "AGENTS.md", *root.glob("*/AGENTS.md")]:
        if file.is_file():
            files.add(file.relative_to(root).as_posix())
    team = {area: {"overlays": [], "skills": []} for area in areas}
    overlays = []
    for name in sorted(files - expected.keys()):
        safe(root, name)
        if name == "CODEOWNERS":
            overlays.append(name)
            continue
        for area, entry in team.items():
            skill = re.fullmatch(
                rf"\.github/skills/(team-{area}-[a-z0-9-]+)/(.+)", name
            )
            if name in overlay_paths([area]) or skill:
                overlays.append(name)
                entry["overlays"].append(name)
                if skill and skill[2] == "SKILL.md":
                    entry["skills"].append(skill[1])
                break
        else:
            drift.append(f"outside overlay: {name}")
    rules = [name for name in files if name.endswith(("instructions.md", "AGENTS.md"))]
    if (root / ".github/copilot-instructions.md").is_file():
        rules.append(".github/copilot-instructions.md")
    drift.extend(lint(root, rules))
    return dict(
        version=state["version"],
        latest=VERSION,
        drift=drift,
        overlays=overlays,
        areas=team,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="gp")
    sub = parser.add_subparsers(dest="action", required=True)
    init = sub.add_parser("init")
    init.add_argument("--areas", required=True)
    init.add_argument("--owner", default="@lab-owner")
    sub.add_parser("check")
    sub.add_parser("report")
    sub.add_parser("upgrade").add_argument("--to", required=True)
    args = parser.parse_args(argv)
    root = Path.cwd().resolve()
    try:
        path = safe(root, MANIFEST)
        if args.action == "init":
            if path.exists():
                raise ValueError("Already initialized. Use gp upgrade.")
            apply(root, areas_from(args.areas), args.owner)
            return 0
        state = json.loads(path.read_text(encoding="utf-8"))
        result = report(root, state)
        if args.action == "report":
            print(json.dumps(result, indent=2))
            return 0
        if args.action == "upgrade":
            if args.to != VERSION:
                raise ValueError(f"Check out the distribution tagged {args.to} first")
            conflicts = [
                item for item in result["drift"] if not item.startswith("outdated:")
            ]
            if conflicts:
                raise ValueError(
                    "Resolve drift before upgrade\n" + "\n".join(conflicts)
                )
            apply(root, state["areas"], state["owner"], state)
            return 0
        print("\n".join(result["drift"]) or f"Golden path {VERSION} clean")
        return int(bool(result["drift"]))
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as error:
        print(f"gp: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
