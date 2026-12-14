"""The Greenbone-side scripts keep the conventions of gvm-tools scripts (CONTRIBUTING.md, 10)."""

from pathlib import Path

SCRIPTS = sorted((Path(__file__).resolve().parents[1] / "scripts").glob("*.gmp.py"))


def test_there_is_a_script():
    assert SCRIPTS


def test_scripts_carry_an_spdx_header_and_the_gvm_script_entry_point():
    for script in SCRIPTS:
        text = script.read_text()
        assert "SPDX-License-Identifier: GPL-3.0-or-later" in text.splitlines()[2]
        assert 'if __name__ == "__gmp__":' in text


def test_scripts_never_handle_a_private_key():
    for script in SCRIPTS:
        code = [
            line for line in script.read_text().splitlines() if not line.lstrip().startswith("#")
        ]
        assert not any("private_key" in line for line in code), script.name
