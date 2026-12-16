from __future__ import annotations

import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from integration.rootless_preflight import (  # noqa: E402
    check_rootless_daemon,
    collect_checks,
    subordinate_id_capacity,
)


class RootlessPreflightTests(unittest.TestCase):
    def test_subordinate_id_capacity_matches_username_or_uid_and_ignores_invalid_rows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "subuid"
            path.write_text("other:100000:131072\nalice:200000:65536\n1001:300000:70000\nalice:x:20\n")
            self.assertEqual(subordinate_id_capacity(path, {"alice", "1001"}), 70000)

    def test_rootless_daemon_query_uses_only_the_explicit_socket(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "docker.sock"
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                listener.bind(str(path))
                run = Mock(return_value=subprocess.CompletedProcess(
                    args=[], returncode=0, stdout=json.dumps(["name=seccomp", "name=rootless"]), stderr="",
                ))
                self.assertEqual(check_rootless_daemon(path, run=run, docker_binary="docker"),
                                 (True, "Selected Docker daemon reports rootless"))
                self.assertEqual(run.call_args.args[0][2], f"unix://{path}")
            finally:
                listener.close()

    def test_rootless_daemon_query_rejects_rootful_and_missing_socket(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing.sock"
            run = Mock(return_value=subprocess.CompletedProcess(
                args=[], returncode=0, stdout='["name=seccomp"]', stderr="",
            ))
            self.assertFalse(check_rootless_daemon(missing, run=run, docker_binary="docker")[0])
            self.assertFalse(run.called)

            path = Path(directory) / "docker.sock"
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                listener.bind(str(path))
                for options in ('["name=seccomp"]', '["name=not-rootless"]', '["name=rootless-compatible"]'):
                    with self.subTest(options=options):
                        run.return_value = subprocess.CompletedProcess(
                            args=[], returncode=0, stdout=options, stderr="",
                        )
                        ok, detail = check_rootless_daemon(path, run=run, docker_binary="docker")
                        self.assertFalse(ok)
                        self.assertIn("does not report rootless", detail)
            finally:
                listener.close()

    def test_collect_checks_reports_missing_prerequisites_without_mutating_host(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subuid, subgid = root / "subuid", root / "subgid"
            subuid.write_text("alice:100000:65536\n")
            subgid.write_text("alice:200000:65536\n")
            checks = collect_checks(
                root / "docker.sock", username="alice", uid=1001,
                subuid_path=subuid, subgid_path=subgid,
                which=lambda _name: None,
                daemon_check=lambda _path: (False, "rootless daemon unavailable"),
            )
            self.assertEqual([name for name, passed, _ in checks if passed], ["subuid", "subgid"])
            self.assertEqual(subuid.read_text(), "alice:100000:65536\n")


if __name__ == "__main__":
    unittest.main()
