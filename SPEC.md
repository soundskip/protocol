# Soundskip v0 specification

This document is the authoritative v0 contract for Soundskip library and app
developers. It defines the HTTP response and exact-window PCM matching algorithm.
The [JSON Schema](segment-response.schema.json) and [OpenAPI description](openapi.json)
are machine-readable companions; they do not express every validation rule here.

V0 is an experimental draft, not a stable v1. It tests unchanged PCM only and
does not define a production skip policy. The wire and algorithm requirements
below determine whether a response resolves to candidate intervals. A client may
choose not to skip even when those requirements pass.

## HTTP contract

```text
GET /v0/episodes/{episodeKey}/segments
```

The service returns `200 application/json` with the shape in
[`examples/demo.json`](examples/demo.json), or `404` for an unknown valid key.
V0 defines no other endpoints or error-body format. Invalid keys must be
rejected; their HTTP status is not specified.

The caller supplies an opaque ASCII key matching the entire pattern
`[a-z0-9][a-z0-9_-]{0,63}`. There is no URL/GUID derivation, normalization, or
case folding. The response key must equal the requested key.

## Response validation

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

Wire JSON must be UTF-8 without a BOM. Schema validation alone is insufficient:
reject duplicate names before a parser discards them, reject fractional or
exponent number tokens (including `0.0` and `0e0`, even for `version`), and enforce
`endMs > startMs`. Duplicate-name comparison uses decoded member names, so
`"version"` and `"\u0076ersion"` are duplicates. Standard JSON syntax applies;
nonfinite tokens such as `NaN` and `Infinity` are invalid. Booleans are not integers.
Array order imposes no chronological requirement.

[`examples/invalid.json`](examples/invalid.json) is an array of named cases.
Each `json` string contains raw wire text that an implementation must reject,
including cases that a schema cannot distinguish after ordinary parsing.

## PCM and matching

Each digest hashes exactly 8000 signed 16-bit little-endian mono samples at
8000 Hz: 16000 raw bytes, without a header. `before` covers
`[startMs - 1000, startMs)`; `after` covers `[endMs, endMs + 1000)` in the
reference. The reference must contain both full windows. Boundaries lie on a
10ms grid originating at sample zero, in both reference and listener.
One millisecond is 8 samples or 16 bytes.

Scan the complete listener at every 80-sample offset where a full window fits,
including the last fitting window. Each side must match exactly once over that
entire listener, independently of the other side. The resolved start is the
before-window end; the resolved end is the after-window start. Require
`start <= end`. A positive gap identifies the candidate ad interval `[start,end)`;
a zero gap means no ad. Never use reference times as listener times or to break
a tie. Search is not restricted to a neighborhood of the reference interval.

Missing or ambiguous anchors, reversed or overlapping anchor windows, or
overlapping positive resolved intervals must cause an implementation to decline
the entire response, without partial intervals. Adjacent positive intervals are
allowed. Zero-length results do not create skips. Return resolved intervals in
input-array order only after every segment passes. An empty `segments` array
resolves to no intervals.

Invalid JSON or metadata, a mismatched key, any non-200 response, or unusable PCM
likewise yields no skip: leave playback unchanged. An incomplete PCM16 sample is
unusable, including when `segments` is empty. There is no fallback to reference
timestamps or partial results. These failure rules apply before any client skip
policy; successful resolution does not require a client to skip.

## Deterministic fixture

[`examples/demo.json`](examples/demo.json) contains the reference metadata for
key `demo`. Implementations using this fixture must preserve its semantic JSON
value; object-member order and whitespace do not matter.

For sample indices `i = 0..7999`, compute with exact integer arithmetic:

```text
sample(i, k) = ((i*i*k + 7919*i + 31*k) % 60001) - 30000
```

Use `k=1` for before and `k=2` for after. Serialize each result as signed PCM16LE
and hash the concatenated bytes with a standard SHA-256 implementation. Hash
raw sample bytes, not text, a WAV header, or host-endian memory. The digests are:

```text
before: a31491cb4a5beaed1e1b4d985784e1a5280ad8fa4164786a18464deb72222ff3
after:  92c22cbe4fee89b53a3c93fa9690b334e7637d5ff693f7db54e5e791b5d21546
```

The demo reference concatenates 1s of silence, before, a 2s silent ad, and after.
Its reference interval is `[2000,4000)` milliseconds. Silence consists of zero
samples. The two anchor windows are the only audio constrained by the digests;
other audio is arbitrary.

[`examples/matching.json`](examples/matching.json) provides matching test vectors
using the unchanged `demo.json` metadata. Its `response` path is relative to the
vector file. For each case, construct listener PCM by concatenating:

```text
silence(prefixMs) || anchor(k=1) || silence(adMs) || anchor(k=2)
```

`prefixMs` and `adMs` are silence durations in milliseconds. `resolvedMs` lists
the expected half-open listener intervals as `[startMs, endMs]` pairs, in
input-array order. A zero-length result is retained in this algorithm output
but creates no skip. The vectors cover the reference, a 1230ms prefix with a
500ms ad, a removed ad, and a listener whose after window is the last fitting
window. All fixture audio is synthetic.

## Limits

V0 defines no audio decoding, resampling, channel mixing, transcoding tolerance,
fuzzy matching, or streaming guarantee. The caller must supply the correct raw
PCM format; bytes alone cannot reveal a wrong sample-rate label. No throughput
or real-podcast accuracy claim is made. Hash matches establish this experiment's
exact-window condition, not ad classification, content authenticity, or permission
to skip.
