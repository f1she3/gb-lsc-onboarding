"""Portable unittest coverage for the standalone gvm-tools example."""

import hashlib
import importlib.util
import io
import unittest
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock
from xml.etree.ElementTree import Element, SubElement

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "onboard-ssh-host.gmp.py"
SPEC = importlib.util.spec_from_file_location("onboard_ssh_host", SCRIPT)
example = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(example)
KEY = "ssh-rsa AAAAfictivepublickey"


def listing(kind, name, number):
    response = Element("response")
    item = SubElement(
        response,
        kind,
        id=f"00000000-0000-0000-0000-{number:012d}",
    )
    SubElement(item, "name").text = name
    return response


class TestOnboardSshHost(unittest.TestCase):
    def setUp(self):
        self.gmp = Mock()
        self.gmp.get_scan_configs.return_value = listing(
            "config",
            "Full and fast",
            1,
        )
        self.gmp.get_port_lists.return_value = listing(
            "port_list",
            "All IANA assigned TCP",
            2,
        )
        self.gmp.get_scanners.return_value = listing(
            "scanner",
            "OpenVAS Default",
            3,
        )
        self.kinds = ("credential", "target", "schedule", "task")
        for number, kind in enumerate(self.kinds, 4):
            getattr(self.gmp, f"get_{kind}s").return_value = Element("response")
            getattr(self.gmp, f"create_{kind}").return_value = Element(
                "response", id=f"00000000-0000-0000-0000-{number:012d}"
            )
        public = Element("response")
        SubElement(SubElement(public, "credential"), "public_key").text = KEY
        self.gmp.get_credential.return_value = public

    def invoke(self, *options):
        args = Namespace(
            script=[str(SCRIPT), "web-01", "192.0.2.10"],
            script_args=list(options),
            username="onboarder",
        )
        with (
            redirect_stdout(io.StringIO()) as out,
            redirect_stderr(io.StringIO()) as err,
        ):
            example.main(self.gmp, args)
        return out.getvalue(), err.getvalue()

    def created(self):
        calls = [call[0] for call in self.gmp.method_calls]
        creates = [name for name in calls if name.startswith("create_")]
        return [name.removeprefix("create_") for name in creates]

    def test_preview_then_apply(self):
        out, err = self.invoke("--dry-run")
        self.assertEqual(out, "")
        self.assertEqual(err.count("would create"), 4)
        self.assertEqual(self.created(), [])
        out, err = self.invoke()
        self.assertEqual(out, KEY + "\n")
        self.assertEqual(err.count(": created"), 4)
        self.assertEqual(self.created(), list(self.kinds))
        self.gmp.get_credential.assert_called_once_with(
            "00000000-0000-0000-0000-000000000004", credential_format="key"
        )

    def test_missing_credential_stops_completion(self):
        with self.assertRaises(SystemExit) as stopped:
            digest = hashlib.sha256(KEY.encode()).hexdigest()
            self.invoke("--require-key-sha256", digest)
        self.assertEqual(stopped.exception.code, 1)
        self.assertEqual(self.created(), [])

    def test_prepare_only(self):
        out, _ = self.invoke("--credential-only")
        self.assertEqual(self.created(), ["credential"])
        self.assertEqual(out, KEY + "\n")

    def test_unrelated_target_is_never_reused(self):
        target = listing("target", "lsc-web-01", 5)
        SubElement(target[0], "hosts").text = "192.0.2.11"
        self.gmp.get_targets.return_value = target
        with self.assertRaises(SystemExit):
            self.invoke()
        self.assertEqual(self.created(), [])
