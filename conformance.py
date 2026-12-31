"""Executable experiment contract; Python 3.10+, standard library only."""

import hashlib
import json
from pathlib import Path
import re
import struct

SAMPLE_RATE = 8000
WINDOW_BYTES = SAMPLE_RATE * 2
GRID_BYTES = 80 * 2
KEY = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
DIGEST = re.compile(r"[0-9a-f]{64}")
ROOT = Path(__file__).resolve().parent


class Decline(ValueError):
    """No safe exact-match result; leave playback unchanged."""


def _reject_number(token):
    raise ValueError(f"non-integer JSON number: {token}")


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def _fields(value, names):
    if type(value) is not dict or set(value) != set(names.split()):
        raise ValueError("unexpected object fields")


def load_response(raw, expected_key):
    """Reject invalid wire JSON, including lexemes a schema cannot distinguish."""
    if not isinstance(expected_key, str) or not KEY.fullmatch(expected_key):
        raise ValueError("invalid requested episodeKey")
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    value = json.loads(raw, object_pairs_hook=_object,
                       parse_float=_reject_number, parse_constant=_reject_number)
    _fields(value, "version episodeKey segments")
    if type(value["version"]) is not int or value["version"] != 0:
        raise ValueError("unsupported version")
    key = value["episodeKey"]
    if not isinstance(key, str) or not KEY.fullmatch(key) or key != expected_key:
        raise ValueError("invalid or mismatched episodeKey")
    if type(value["segments"]) is not list:
        raise ValueError("segments must be an array")
    for segment in value["segments"]:
        _fields(segment, "category startMs endMs algorithm before after")
        if segment["category"] != "sponsor":
            raise ValueError("unsupported category")
        if segment["algorithm"] != "pcm8k-sha256-v0":
            raise ValueError("unsupported algorithm")
        for field in ("startMs", "endMs"):
            time = segment[field]
            if type(time) is not int or not 1000 <= time <= 86400000 or time % 10:
                raise ValueError("invalid reference time")
        if segment["endMs"] <= segment["startMs"]:
            raise ValueError("endMs must exceed startMs")
        for field in ("before", "after"):
            digest = segment[field]
            if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
                raise ValueError("invalid digest")
    return value


def anchor(k):
    """Return the caller-specified demo samples as raw signed PCM16LE."""
    return b"".join(struct.pack("<h", ((i*i*k + 7919*i + 31*k) % 60001) - 30000)
                    for i in range(SAMPLE_RATE))


def demo_pcm(ad_ms=2000, prefix_ms=1000):
    """Silence filler + before + silence ad + after; durations are on the grid."""
    if any(type(ms) is not int or ms < 0 or ms % 10 for ms in (ad_ms, prefix_ms)):
        raise ValueError("demo duration must be a nonnegative 10ms multiple")
    return (bytes(prefix_ms * 16) + anchor(1)
            + bytes(ad_ms * 16) + anchor(2))


def resolve(pcm, response):
    """Return listener [startMs, endMs) pairs from a load_response result, or decline."""
    if len(pcm) % 2:
        raise Decline("incomplete PCM16 sample")
    targets = {segment[side] for segment in response["segments"]
               for side in ("before", "after")}
    if not targets:
        return []
    matches = {digest: [] for digest in targets}
    view = memoryview(pcm)
    for offset in range(0, len(pcm) - WINDOW_BYTES + 1, GRID_BYTES):
        digest = hashlib.sha256(view[offset:offset + WINDOW_BYTES]).hexdigest()
        if digest in matches:
            matches[digest].append(offset // 16)
    intervals = []
    for segment in response["segments"]:
        before, after = (matches[segment[side]] for side in ("before", "after"))
        if len(before) != 1 or len(after) != 1:
            raise Decline("missing or ambiguous anchor")
        start, end = before[0] + 1000, after[0]
        if start > end:
            raise Decline("reversed or overlapping anchors")
        intervals.append((start, end))
    positive = sorted((start, end) for start, end in intervals if start < end)
    if any(right[0] < left[1] for left, right in zip(positive, positive[1:])):
        raise Decline("overlapping resolved segments")
    return intervals


def check_demo():
    response = load_response((ROOT / "examples/demo.json").read_bytes(), "demo")
    segment = response["segments"][0]
    reference = demo_pcm()
    if (len(response["segments"]) != 1
            or (segment["startMs"], segment["endMs"]) != (2000, 4000)):
        raise ValueError("unexpected demo reference interval")
    for side, start, end in (("before", 1000, 2000), ("after", 4000, 5000)):
        if reference[start * 16:end * 16] != anchor(1 if side == "before" else 2):
            raise ValueError("incorrect reference layout")
        digest = hashlib.sha256(reference[start * 16:end * 16]).hexdigest()
        if digest != segment[side]:
            raise ValueError(f"incorrect {side} digest")
        print(f"{side}: {digest}")
    for label, pcm, expected in (
        ("reference", reference, [(2000, 4000)]),
        ("shifted listener", demo_pcm(ad_ms=500, prefix_ms=1230), [(2230, 2730)]),
        ("ad removed", demo_pcm(ad_ms=0), [(2000, 2000)]),
    ):
        result = resolve(pcm, response)
        if result != expected:
            raise ValueError(f"incorrect {label} result: {result}")
        print(f"{label}: {result}")


if __name__ == "__main__":
    check_demo()
