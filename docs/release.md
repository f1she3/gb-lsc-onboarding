# Preparing v0.1.0

Use [issue #7](https://github.com/f1she3/gb-lsc-onboarding/issues/7) to track the first release. The repository has been public since 2026-12-29.

The release requires one [live installation](acceptance.md#live-verification) verified from the README, #3 completed and the automated check below passing. The maintainer dropped an earlier requirement for a second independent installation.

## Check the release candidate

From the repository root, run the following command with Python 3.11 or later and GitHub CLI access to this repository, its issues and its Actions runs.

```sh
uv run --locked python scripts/check_release.py
```

The script makes read-only GitHub requests against `f1she3/gb-lsc-onboarding`. It prints the candidate commit on GitHub's `main` branch. Local edits and unmerged pull requests do not count.

| Exit code | Meaning |
|---|---|
| 0 | Automated checks passed. Continue the manual review for the printed commit. |
| 1 | At least one release requirement is pending. Review every reported item. |
| 2 | Evidence could not be verified. Check GitHub access and retry. |

The check requires squash-only merging with the PR title, completed issues #3 through #6, a successful push workflow for the candidate, and successful checks, Gitleaks and four Linux role jobs. It also checks the project version, changelog heading and README status. A change to `main` during the check invalidates the result.

## Review before the release

1. Review the [release checklist](upstream.md#release-checklist) and the evidence behind #3 and #4. Confirm one live installation, including the authenticated report outcome. A simulated manager or a skipped host cannot provide this evidence.
2. After verification, prepare a release PR that updates the README status, sets the project version to `0.1.0`, refreshes `uv.lock` with `uv lock` and adds a `## 0.1.0` section to the changelog. Include known limitations and recovery guidance.
3. Review the full history, including commit messages, tracked files and deleted content. Check repository metadata, issues, attachments and CI logs for sensitive data before changing visibility. Keep sensitive details out of the public record.
4. After the release PR merges, run the check again. Record the reviewed commit and outcomes in #7. Recheck if the candidate changes.
5. Changing visibility and publishing the release each require a separate maintainer decision. Follow #7 for branch rules, required jobs, secret scanning, private reporting, the tag and release. Use an annotated tag and verify that it points to the reviewed commit. Signing it is optional. The script performs none of these actions.

## Publication settings

Before approving visibility, review the author and committer names and email addresses across all published refs. A new no-reply address only affects future commits. Review closed conversations and historical [Actions logs](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility) as well as the current tree. Record the reviewed commit and any material still awaiting approval privately.

Check these settings again immediately after changing visibility. Availability depends on the repository plan.

| Setting | Expected result |
|---|---|
| Merge methods | Squash only, using the validated PR title and an empty body |
| Active branch ruleset targeting `main` | Require pull requests, linear history and successful status checks. Block deletion and force pushes. |
| Active tag ruleset targeting `v*` | Block deletion, updates and force pushes, so a published version cannot move. |
| Required GitHub Actions checks | `checks`, `gitleaks`, `role (debian:12-slim)`, `role (debian:13-slim)`, `role (ubuntu:24.04)`, `role (rockylinux/rockylinux:9)` |
| Secret protection | Confirm secret scanning and push protection are enabled. Keep the local hooks and Gitleaks job. |
| Private vulnerability reporting | Enable reporting and verify the button described in [SECURITY.md](../SECURITY.md). |

Confirm the rules match [CI](../.github/workflows/ci.yml) and the check names in [the release script](../scripts/check_release.py). Verify the release commit still matches the reviewed candidate before tagging.
