#!/usr/bin/env python3
"""Check built Soundskip CLI/server binaries against the protocol demo fixture."""

import argparse
import http.client
import json
from pathlib import Path
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import wave

import conformance as c


def write_wav(path, pcm):
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, c.SAMPLE_RATE, 0, "NONE", "not compressed"))
        wav.writeframes(pcm)


def run(command, cwd):
    print("+", shlex.join(map(str, command)), flush=True)
    result = subprocess.run(
        list(map(str, command)), cwd=cwd, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30,
    )
    if result.stderr:
        print(result.stderr.decode("utf-8", errors="replace"), file=sys.stderr)
    if result.returncode:
        raise RuntimeError(f"command exited {result.returncode}: "
                           f"{result.stdout.decode(errors='replace')}")
    return result.stdout


def fetch(port, path):
    # Direct loopback HTTP avoids environment proxies and redirect following.
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=0.5)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.getheader("Content-Type", ""), response.read()
    finally:
        connection.close()


def fetch_when_ready(server, port):
    deadline = time.monotonic() + 10
    last_error = "no response"
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"server exited with status {server.returncode}")
        try:
            status, content_type, body = fetch(port, "/v0/episodes/demo/segments")
            if status == 200:
                if content_type.split(";", 1)[0].strip().lower() != "application/json":
                    raise RuntimeError(f"expected application/json, got {content_type!r}")
                return body
            last_error = f"HTTP {status}: {body.decode(errors='replace')}"
        except (OSError, http.client.HTTPException) as error:
            last_error = str(error)
        time.sleep(0.05)
    raise RuntimeError(f"server not ready after 10s: {last_error}")


def stop(server):
    if server.poll() is None:
        server.terminate()
        try:
            server.wait(timeout=3)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def check(args, root):
    fixture = args.fixture.read_bytes()
    expected_marker = c.load_response(fixture, "demo")
    annotations = root / "annotations"
    annotations.mkdir()
    (annotations / "demo.json").write_bytes(fixture)
    reference = root / "reference.wav"
    write_wav(reference, c.demo_pcm())
    marked = run([args.soundskip, "mark", reference, "--episode", "demo",
                  "--start-ms", "2000", "--end-ms", "4000"], root)
    marker = c.load_response(marked, "demo")
    if marker != expected_marker:
        raise RuntimeError("marker does not match protocol fixture\n"
                           f"marker: {json.dumps(marker, sort_keys=True)}\n"
                           f"fixture: {json.dumps(expected_marker, sort_keys=True)}")
    print("PASS: marker matches protocol fixture", flush=True)

    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    command = [str(args.server), "-dir", str(annotations),
               "-addr", f"127.0.0.1:{port}"]
    print("+", shlex.join(command), flush=True)
    log_path = root / "server.log"
    with log_path.open("wb") as log:
        server = subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL,
                                  stdout=log, stderr=subprocess.STDOUT)
        try:
            raw_response = fetch_when_ready(server, port)
            response_path = root / "server-response.json"
            response_path.write_bytes(raw_response)
            response = c.load_response(raw_response, "demo")
            if response != expected_marker:
                raise RuntimeError("server response does not match protocol fixture: "
                                   + raw_response.decode(errors="replace"))
            print("PASS: server response matches protocol fixture", flush=True)
            status, _, _ = fetch(port, "/v0/episodes/missing/segments")
            if status != 404:
                raise RuntimeError(f"unknown episode: expected HTTP 404, got {status}")
            print("PASS: unknown episode returns HTTP 404", flush=True)
            for name, pcm in (
                ("reference", c.demo_pcm()),
                ("earlier-offset", c.demo_pcm(ad_ms=2000, prefix_ms=250)),
                ("longer-ad", c.demo_pcm(ad_ms=3000, prefix_ms=250)),
                ("shorter-ad", c.demo_pcm(ad_ms=500, prefix_ms=1230)),
                ("empty-break", c.demo_pcm(ad_ms=0, prefix_ms=250)),
            ):
                target = root / f"{name}.wav"
                write_wav(target, pcm)
                result = run([args.soundskip, "resolve", target,
                              "--episode", "demo", "--annotations", response_path], root)
                segments = [{"category": "sponsor", "startMs": start, "endMs": end}
                            for start, end in c.resolve(pcm, response) if start < end]
                expected = {"version": 0, "episodeKey": "demo", "segments": segments}
                if (json.dumps(json.loads(result), sort_keys=True)
                        != json.dumps(expected, sort_keys=True)):
                    raise RuntimeError(f"{name}: expected {expected}, got {result!r}")
                print(f"PASS: {name}: {segments}", flush=True)
        finally:
            stop(server)
            log.flush()
            server_log = log_path.read_text(errors="replace")
            if server_log:
                print("\nServer log:\n" + server_log, file=sys.stderr)
    print("PASS: all Soundskip interoperability checks")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Uses temporary files and loopback only; deletes artifacts on exit. "
               "Requires Python 3.10+ and built commands. "
               "The ephemeral port has a small bind/start race.",
    )
    parser.add_argument("soundskip", type=Path, help="built Rust soundskip command")
    parser.add_argument("server", type=Path, help="built Go soundskip-server command")
    parser.add_argument("fixture", type=Path, nargs="?",
                        default=c.ROOT / "examples/demo.json",
                        help="demo-compatible protocol fixture "
                             "(default: examples/demo.json beside this script)")
    args = parser.parse_args(argv)
    for name in ("soundskip", "server", "fixture"):
        path = getattr(args, name).expanduser().resolve()
        if not path.is_file():
            parser.error(f"{name} is not a file: {path}")
        setattr(args, name, path)
    try:
        with tempfile.TemporaryDirectory(prefix="soundskip-interop-") as directory:
            check(args, Path(directory))
    except (OSError, ValueError, RuntimeError, http.client.HTTPException,
            subprocess.SubprocessError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted; temporary files and server cleaned up.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
