# Soundskip protocol experiment

A shared response format and reproducible PCM fixture for the first end-to-end
Soundskip experiment. This is an independent draft, not a stable v1. It tests
unchanged PCM only; it does not define a production skip policy.

## Quick start

Requires Python 3.10+; no packages to install. From this checkout:

```sh
python3 conformance.py
python3 -m unittest -v
```

The check derives both anchor digests from samples, validates
[`examples/demo.json`](examples/demo.json), and prints:

```text
before: a31491cb4a5beaed1e1b4d985784e1a5280ad8fa4164786a18464deb72222ff3
after: 92c22cbe4fee89b53a3c93fa9690b334e7637d5ff693f7db54e5e791b5d21546
reference: [(2000, 4000)]
shifted listener: [(2230, 2730)]
ad removed: [(2000, 2000)]
```

Tests cover the portable raw-JSON cases in
[`examples/invalid.json`](examples/invalid.json), field/number validation, and
matching failures. Two additional schema-engine tests run if `jsonschema` is
installed; otherwise those tests are explicitly skipped.

## Optional interoperability test

With built [SDK](https://github.com/soundskip/sdk) and
[server](https://github.com/soundskip/server) binaries, run:

```sh
python3 check-soundskip.py /path/to/soundskip /path/to/soundskip-server
```

This standard-library-only test generates synthetic WAVs, checks CLI marking,
serves the fixture over loopback HTTP, and checks local resolution against
`conformance.py`, including changed ad lengths and an empty break. It needs no
sibling checkouts or podcast files. Temporary files and the server are cleaned
up on exit. The fixture defaults to this repo's `examples/demo.json` regardless
of the working directory; an optional third argument selects a demo-compatible
fixture. The server uses an ephemeral loopback port with a small bind/start race.

The separate [Interoperability workflow](.github/workflows/interoperability.yml)
builds public `soundskip/sdk` and `soundskip/server` main against
`soundskip/protocol` main on manual dispatch and Mondays at 06:23 UTC. It logs
the tested revisions and does not run on pull requests or change required CI.

## HTTP contract

`GET /v0/episodes/{episodeKey}/segments` returns `200 application/json` with
the fixture's shape, or `404` for an unknown valid key. This draft defines no
other endpoints or error-body format. Invalid keys must be rejected; their HTTP
status is not specified here.

The caller supplies an opaque ASCII key matching
`[a-z0-9][a-z0-9_-]{0,63}`. No URL/GUID derivation, normalization, or case folding.
The response key must equal the requested key. All three repos keep a
semantically identical fixture at `examples/demo.json`; object-member order and
JSON whitespace do not matter.

[`segment-response.schema.json`](segment-response.schema.json) uses JSON Schema
Draft 2020-12. Every listed field is required; no additional fields or duplicate
member names are allowed at any object depth:

- Response: `version` is integer `0`, `episodeKey` is the key above, and
  `segments` is an array, possibly empty.
- Segment: `category` is `sponsor`; `algorithm` is `pcm8k-sha256-v0`;
  `startMs` and `endMs` are decimal integer tokens without fractions or
  exponents, both multiples of 10, with
  `1000 <= startMs < endMs <= 86400000`.
- `before` and `after` are lowercase, 64-character hexadecimal SHA-256 digests.

Wire JSON is UTF-8 without a BOM. Schema validation alone is insufficient:
reject duplicate names before a parser discards them, reject fractional or
exponent number tokens (including `0.0` and `0e0`), and enforce `endMs > startMs`.
`load_response` in [`conformance.py`](conformance.py) performs those checks.
Array order imposes no chronological requirement.

## PCM and matching

Each digest hashes exactly 8000 signed 16-bit little-endian mono samples at
8000 Hz: 16000 raw bytes, without a header. `before` covers
`[startMs - 1000, startMs)`; `after` covers `[endMs, endMs + 1000)` in the
reference. The reference must contain both full windows. Boundaries lie on a
10ms grid originating at sample zero, in both reference and listener.

Scan the complete listener at every 80-sample offset where a full window fits,
including the last fitting window. Each side must match exactly once over that
entire listener, independently of the other side. The resolved start is the
before-window end; the resolved end is the after-window start. Require
`start <= end`. A positive gap identifies the candidate ad interval `[start,end)`;
a zero gap means no ad. Never use reference times as listener times or to break
a tie. Search is not restricted to a neighborhood of the reference interval.

Missing/ambiguous anchors, reversed/overlapping anchor windows, or overlapping
positive resolved intervals cause the checker to decline the entire response,
without partial intervals. Adjacent positive intervals are allowed. Zero-length
results do not create skips. Invalid JSON/metadata, a mismatched key, any non-200
response, or unusable PCM likewise yields no skip: leave playback unchanged.
The Python checker raises `ValueError` for invalid metadata and `Decline` for
unresolvable PCM; it returns intervals in input-array order only after all pass.

## Porting the fixture

For sample indices `i = 0..7999`, compute with exact integer arithmetic:

```text
sample(i, k) = ((i*i*k + 7919*i + 31*k) % 60001) - 30000
```

Use `k=1` for before and `k=2` for after; serialize each result as signed PCM16LE
and hash the concatenated bytes with a standard SHA-256 implementation.
The demo reference concatenates 1s of silence, before, a 2s silent ad, and after.
Other audio is arbitrary. The checker also changes the prefix to 1230ms and ad
to 500ms, then removes the ad, without changing the metadata.

Port `load_response` and `resolve` independently; preserve strict parsing before
schema validation, 80-sample scan steps, whole-listener uniqueness, and half-open
interval arithmetic. One millisecond is 8 samples or 16 bytes. Preserve signed
samples and little-endian packing rather than hashing text, a WAV header, or
host-endian memory. Serve the checked-in JSON fixture, not generated metadata.

## Limits

No audio decoding, resampling, channel mixing, transcoding tolerance, fuzzy
matching, or streaming guarantee. The checker assumes the caller supplies the
correct raw PCM format and scans it by brute force; it cannot detect a wrong
sample-rate label from bytes. No throughput or real-podcast accuracy claim is
made. Hash matches establish this experiment's exact-window condition, not ad
classification, content authenticity, or permission to skip.
