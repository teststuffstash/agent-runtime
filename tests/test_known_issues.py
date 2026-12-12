"""agent-base/known-issues.json — the recorded upstream bugs of the image's devbox packages.

An entry replaces a hand pin: the package stays `@latest`, and homelab's weekly lock job
(scripts/devbox-update.sh §KNOWN ISSUES) reads each entry's upstream issue on every pass and deletes
the entry in its own PR once the issue is closed AND that pass moved the package's version. The
migration lens reads the file and treats a recorded, still-open upstream issue as known.

Hermetic like the rest of tests/: the shape is checked here, the upstream state is the weekly job's.
Expected from the contract above: the file parses; every entry names a package the image installs
(a `<package>@…` entry of agent-base/devbox.json) and an upstream `owner/repo#N`; a package that is
recorded is not also version-pinned (the record replaces the pin, and a pin never moves on its own).
"""

from __future__ import annotations

import json
import pathlib
import re

_BASE = pathlib.Path(__file__).resolve().parent.parent / "agent-base"
_FILE = _BASE / "known-issues.json"
_REQUIRED = ("package", "upstream", "since", "symptom", "workaround")


def _issues() -> list[dict]:
    return json.loads(_FILE.read_text(encoding="utf-8"))["issues"]


def _packages() -> dict[str, str]:
    pkgs = json.loads((_BASE / "devbox.json").read_text(encoding="utf-8"))["packages"]
    out = {}
    for p in pkgs:
        if "@" in p and not p.startswith("github:"):
            name, ver = p.rsplit("@", 1)
            out[name] = ver
    return out


def test_file_parses_with_an_issues_list():
    assert isinstance(_issues(), list)


def test_every_entry_has_the_fields():
    for e in _issues():
        missing = [k for k in _REQUIRED if not str(e.get(k, "")).strip()]
        assert not missing, f"{e.get('package')}: missing {missing}"


def test_upstream_is_owner_repo_number():
    for e in _issues():
        assert re.fullmatch(r"[\w.-]+/[\w.-]+#\d+", e["upstream"]), e["upstream"]


def test_every_package_is_installed_and_not_pinned():
    pkgs = _packages()
    for e in _issues():
        assert e["package"] in pkgs, f"{e['package']} is not an agent-base/devbox.json package"
        assert pkgs[e["package"]] == "latest", (
            f"{e['package']} is recorded AND pinned at {pkgs[e['package']]}: the record replaces the pin"
        )
