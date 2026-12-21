"""Offline release checks with simulated GitHub responses."""

import base64
import importlib.util
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check_release.py"
SPEC = importlib.util.spec_from_file_location("check_release", SCRIPT)
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)
SHA = "0" * 40


@pytest.fixture
def evidence(monkeypatch):
    result = {
        "": {
            "allow_squash_merge": True,
            "allow_merge_commit": False,
            "allow_rebase_merge": False,
            "squash_merge_commit_title": "PR_TITLE",
        },
        "/commits/main": {"sha": SHA},
        f"/actions/workflows/ci.yml/runs?branch=main&event=push&head_sha={SHA}&per_page=1": {
            "workflow_runs": [{"id": 1, "head_sha": SHA, "conclusion": "success"}]
        },
        "/actions/runs/1/jobs?per_page=100": {
            "jobs": [{"name": name, "conclusion": "success"} for name in release.REQUIRED_JOBS]
        },
    }
    for number in (3, 4, 5, 6):
        result[f"/issues/{number}"] = {"state": "closed", "state_reason": "completed"}
    for path, content in {
        "README.md": "First release",
        "CHANGELOG.md": "## 0.1.0",
        "pyproject.toml": '[project]\nversion = "0.1.0"',
    }.items():
        result[f"/contents/{path}?ref={SHA}"] = {
            "encoding": "base64",
            "content": base64.b64encode(content.encode()).decode(),
        }
    monkeypatch.setattr(release, "github", lambda path="": result[path])
    return result


@pytest.mark.usefixtures("evidence")
def test_success_still_calls_for_manual_review(capsys):
    assert release.main() == 0
    assert "manual review" in capsys.readouterr().out


def test_closed_without_completion_and_missing_job_block_release(evidence, capsys):
    evidence["/issues/3"]["state_reason"] = "not_planned"
    evidence[""]["allow_merge_commit"] = True
    jobs = evidence["/actions/runs/1/jobs?per_page=100"]["jobs"]
    jobs[:] = [job for job in jobs if job["name"] != "gitleaks"]
    assert release.main() == 1
    output = capsys.readouterr().out
    for reason in ("#3", "gitleaks", "squash-only"):
        assert reason in output


def test_ci_for_another_revision_cannot_pass(evidence):
    assert list(release.ci_blockers(SHA)) == []
    run = next(item for item in evidence.values() if "workflow_runs" in item)
    run["workflow_runs"][0]["head_sha"] = "1" * 40
    assert list(release.ci_blockers(SHA))


def test_changed_main_and_pre_release_metadata_are_reported_together(evidence):
    evidence["/commits/main"]["sha"] = "1" * 40
    for path, content in {
        "README.md": "Pre-alpha",
        "CHANGELOG.md": "## 0.1.01",
        "pyproject.toml": '[project]\nversion = "0.0.0"',
    }.items():
        evidence[f"/contents/{path}?ref={SHA}"]["content"] = base64.b64encode(content.encode())
    reasons = list(release.blockers(SHA))
    assert len(reasons) == 4
    assert "moved" in reasons[-1]


def test_github_failure_is_distinct_from_unmet_requirements(monkeypatch, capsys):
    run = Mock(side_effect=subprocess.CalledProcessError(1, ["gh"], stderr=b"fictive"))
    monkeypatch.setattr(release.subprocess, "run", run)
    assert release.main() == 2
    assert run.call_args.args[0][:4] == ["gh", "api", "--method", "GET"]
    assert "fictive" not in capsys.readouterr().err
