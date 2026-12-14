# SPDX-FileCopyrightText: 2026 f1she3
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Create what a daily authenticated scan of one host needs, and print its public key.

Run it with gvm-script, as a dedicated gvmd user with the User role, never admin:

    gvm-script --config <gvm-tools.conf> socket onboard-ssh-host.gmp.py \\
        <name> <host> [--daily-at HH:MM] [--timezone Area/City] [--dry-run]

Contract, relied on by playbooks/onboard.yml:

- It creates a credential (username + SSH key, without a private key, so gvmd generates the
  pair), a target for the one host, a daily schedule shared by every host scanned at that
  time, and a "Full and fast" task. Object names derive from <name>, so a rerun finds them.
- It never modifies or deletes anything: an object that exists is reused as it is, and one
  that conflicts (another host, another login) stops the run with a message.
- stdout carries the public key and nothing else; stderr carries one line per object,
  "<kind> <object name>: created | exists | would create".
- No private key is ever read, sent or printed.

Status: interface only. The implementation is being ported (docs/design.md, D1, D2, D5).
"""

import sys


def main(gmp, args) -> None:  # noqa: ARG001  (signature imposed by gvm-script)
    print("onboard-ssh-host: not implemented yet, see docs/design.md", file=sys.stderr)
    sys.exit(1)


if __name__ == "__gmp__":
    main(gmp, args)  # noqa: F821  (gmp and args are injected by gvm-script)
