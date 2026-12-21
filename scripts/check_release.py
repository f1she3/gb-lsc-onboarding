# SPDX-FileCopyrightText: 2026 f1she3
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the first release prerequisites against GitHub without modifying the repository."""

import base64
import json
import re
import subprocess
import sys
import tomllib

REPOSITORY = "f1she3/gb-lsc-onboarding"
VERSION = "0.1.0"
REQUIRED_JOBS = {
    "checks",
    "gitleaks",
    "role (debian:12-slim)",
    "role (debian:13-slim)",
    "role (ubuntu:24.04)",
    "role (rockylinux/rockylinux:9)",
}


def github(path=""):
    result = subprocess.run(  # noqa: S603 - fixed GitHub CLI, read-only requests
        ["gh", "api", "--method", "GET", f"repos/{REPOSITORY}{path}"],  # noqa: S607
        capture_output=True,
        check=True,
        timeout=30,
    )
    return json.loads(result.stdout)


def at_revision(filename, sha):
    data = github(f"/contents/{filename}?ref={sha}")
    if data["encoding"] != "base64":
        raise ValueError("Unexpected content encoding")
    return base64.b64decode(data["content"]).decode()


def ci_blockers(sha):
    runs = github(
        f"/actions/workflows/ci.yml/runs?branch=main&event=push&head_sha={sha}&per_page=1"
    )["workflow_runs"]
    if not runs or runs[0]["head_sha"] != sha:
        yield "No main push CI run for the candidate commit."
        return
    run = runs[0]
    if run["conclusion"] != "success":
        yield "The latest main push CI run has not passed."
    jobs = github(f"/actions/runs/{run['id']}/jobs?per_page=100")["jobs"]
    passed = {job["name"] for job in jobs if job["conclusion"] == "success"}
    for job in sorted(REQUIRED_JOBS - passed):
        yield f"Missing or unsuccessful CI job {job}."


def blockers(sha):
    repo = github()
    if (
        not repo["allow_squash_merge"]
        or repo["allow_merge_commit"]
        or repo["allow_rebase_merge"]
        or repo["squash_merge_commit_title"] != "PR_TITLE"
    ):
        yield "Restore squash-only merging with the PR title."
    for number in (3, 4, 5, 6):
        issue = github(f"/issues/{number}")
        if issue["state"] != "closed" or issue["state_reason"] != "completed":
            yield f"Issue #{number} still requires completion."
    yield from ci_blockers(sha)
    if "pre-alpha" in at_revision("README.md", sha).lower():
        yield "README still identifies the project as pre-alpha."
    changes = at_revision("CHANGELOG.md", sha)
    if not re.search(rf"^## \[?{re.escape(VERSION)}\]?(?: |$)", changes, re.MULTILINE):
        yield f"CHANGELOG has no {VERSION} entry."
    project = tomllib.loads(at_revision("pyproject.toml", sha))
    if project["project"]["version"] != VERSION:
        yield f"Project version differs from {VERSION}."
    if github("/commits/main")["sha"] != sha:
        yield "The main branch moved during verification. Run the check again."


def main():
    try:
        sha = github("/commits/main")["sha"]
        print(f"Checking {REPOSITORY} main at {sha} for v{VERSION}")
        pending = list(blockers(sha))
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError):
        print(
            "Could not verify release evidence. Check gh authentication and access.",
            file=sys.stderr,
        )
        return 2
    for reason in pending:
        print(f"BLOCKED - {reason}")
    if pending:
        return 1
    print(
        "Automated checks passed. Complete the manual review in issue #7 before publication."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
