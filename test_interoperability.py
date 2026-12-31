import contextlib
import http.client
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch
import wave

import conformance as c

SPEC = importlib.util.spec_from_file_location("interoperability", c.ROOT / "check-soundskip.py")
interop = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(interop)


class InteroperabilityTests(unittest.TestCase):
    def test_wav_preserves_conformance_samples(self):
        pcm = c.demo_pcm(ad_ms=500, prefix_ms=1230)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "demo.wav"
            interop.write_wav(path, pcm)
            with wave.open(str(path), "rb") as wav:
                self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()),
                                 (1, 2, c.SAMPLE_RATE))
                self.assertEqual(wav.readframes(wav.getnframes()), pcm)

    def test_main_defaults_to_repo_fixture_and_cleans_up(self):
        with patch.object(interop, "check") as check:
            self.assertEqual(interop.main(["conformance.py", "conformance.py"]), 0)
        args, root = check.call_args.args
        self.assertEqual(args.fixture, c.ROOT / "examples/demo.json")
        self.assertEqual(args.soundskip, c.ROOT / "conformance.py")
        self.assertFalse(root.exists())

    def test_main_accepts_explicit_fixture(self):
        with patch.object(interop, "check") as check:
            self.assertEqual(interop.main(["conformance.py", "conformance.py",
                                           "examples/demo.json"]), 0)
        self.assertEqual(check.call_args.args[0].fixture, c.ROOT / "examples/demo.json")

    def test_main_failure_cleans_up(self):
        for error in (RuntimeError("failed"), subprocess.TimeoutExpired("tool", 30),
                      http.client.BadStatusLine("bad HTTP"), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__), \
                    patch.object(interop, "check", side_effect=error) as check, \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(interop.main(["conformance.py", "conformance.py"]),
                                 130 if isinstance(error, KeyboardInterrupt) else 1)
                self.assertFalse(check.call_args.args[1].exists())

    def test_main_rejects_missing_binary(self):
        with tempfile.TemporaryDirectory() as directory, \
                contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as error:
            interop.main([str(Path(directory) / "missing"), "conformance.py"])
        self.assertEqual(error.exception.code, 2)

    def test_ready_response_requires_json(self):
        for content_type in ("application/json", "application/json; charset=utf-8"):
            with self.subTest(content_type=content_type), \
                    patch.object(interop, "fetch", return_value=(200, content_type, b"{}")):
                self.assertEqual(interop.fetch_when_ready(Mock(poll=Mock(return_value=None)), 1),
                                 b"{}")
        with patch.object(interop, "fetch", return_value=(200, "text/html", b"{}")), \
                self.assertRaisesRegex(RuntimeError, "application/json"):
            interop.fetch_when_ready(Mock(poll=Mock(return_value=None)), 1)

    def test_readiness_retries_connection_failure(self):
        with patch.object(interop, "fetch", side_effect=[ConnectionRefusedError(),
                          (200, "application/json", b"{}")]) as fetch, \
                patch.object(interop.time, "sleep"):
            self.assertEqual(interop.fetch_when_ready(Mock(poll=Mock(return_value=None)), 1),
                             b"{}")
        self.assertEqual(fetch.call_count, 2)

    def test_readiness_detects_server_exit(self):
        with self.assertRaisesRegex(RuntimeError, "server exited with status 1"):
            interop.fetch_when_ready(Mock(poll=Mock(return_value=1), returncode=1), 1)

    def test_resolution_failure_stops_server(self):
        fixture = (c.ROOT / "examples/demo.json").read_bytes()
        server = Mock(poll=Mock(return_value=None))
        reservation = MagicMock()
        reservation.__enter__.return_value.getsockname.return_value = ("127.0.0.1", 1234)
        args = Mock(fixture=c.ROOT / "examples/demo.json", soundskip=Path("sdk"),
                    server=Path("server"))
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(interop.socket, "socket", return_value=reservation), \
                patch.object(interop.subprocess, "Popen", return_value=server), \
                patch.object(interop, "fetch_when_ready", return_value=fixture), \
                patch.object(interop, "fetch", return_value=(404, "", b"")), \
                patch.object(interop, "run", side_effect=[fixture, RuntimeError("resolve failed")]), \
                contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(RuntimeError, "resolve failed"):
            interop.check(args, Path(directory))
        server.terminate.assert_called_once_with()
        server.wait.assert_called_once_with(timeout=3)

    def test_stop_escalates_to_kill(self):
        server = Mock(poll=Mock(return_value=None),
                      wait=Mock(side_effect=[subprocess.TimeoutExpired("server", 3), 0]))
        interop.stop(server)
        server.terminate.assert_called_once_with()
        server.kill.assert_called_once_with()
        self.assertEqual(server.wait.call_count, 2)


if __name__ == "__main__":
    unittest.main()
