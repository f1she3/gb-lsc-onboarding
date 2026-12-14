# Security policy

## Reporting a vulnerability

Please report it privately with GitHub's "Report a vulnerability" button (Security tab of this repository), never in a public issue. Include the commit, what you observed and how to reproduce it. This is a personal project: expect a first answer within a week, on a best-effort basis.

## Supported versions

Only the latest commit on `main`, until a first release.

## Scope

This tool configures SSH access on the hosts it onboards. In scope: anything that lets the scan account do more than run unprivileged commands from the scanner's addresses, or that exposes a private key. Vulnerabilities in Greenbone itself go to Greenbone, as its [security policy](https://github.com/greenbone/.github/blob/main/SECURITY.md) explains.
