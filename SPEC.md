# Soundskip v0 specification

This is the authoritative v0 wire and exact-window PCM matching contract for
library and app developers. V0 is an experimental draft for unchanged PCM, not
a stable v1 or a production skip policy. A client may choose not to skip a
successfully matched candidate. The [JSON Schema](segment-response.schema.json)
and [OpenAPI description](openapi.json) do not express every rule below.

## HTTP contract

```text
GET /v0/episodes/{episodeKey}/segments
```

A known key returns `200 application/json`; an unknown valid key returns `404`.
V0 defines no other endpoints or error-body format. Invalid keys must be
rejected; their HTTP status is unspecified.

The caller supplies an opaque ASCII key matching the entire pattern
`[a-z0-9][a-z0-9_-]{0,63}`. There is no URL/GUID derivation, normalization, or
case folding. The response key must equal the requested key.

## Response validation

[`examples/demo.json`](examples/demo.json) is a response for key `demo`:

```json
{
  "version": 0,
  "episodeKey": "demo",
  "segments": [{
    "category": "sponsor",
    "startMs": 2000,
    "endMs": 4000,
    "algorithm": "pcm8k-sha256-v0",
    "before": "a31491cb4a5beaed1e1b4d985784e1a5280ad8fa4164786a18464deb72222ff3",
    "after": "92c22cbe4fee89b53a3c93fa9690b334e7637d5ff693f7db54e5e791b5d21546"
  }]
}
```

The [Draft 2020-12 schema](segment-response.schema.json) requires every listed
field and forbids additional fields at every object depth:

- `version` is integer `0`; `episodeKey` follows the key rules above;
  `segments` is an array, possibly empty and in any order.
- Each segment has `category` equal to `sponsor` and `algorithm` equal to
  `pcm8k-sha256-v0`. Reference times are multiples of 10 milliseconds, with
  `1000 <= startMs < endMs <= 86400000`.
- `before` and `after` are lowercase, 64-character hexadecimal SHA-256 digests.

Wire JSON must be UTF-8 without a BOM. The `version` value must use the literal
JSON token `0`, not `-0`. Beyond schema validation, reject duplicate member names
at every depth before a parser discards them, reject fractional or
exponent number tokens (including `0.0` and `0e0` for `version`), and enforce
`endMs > startMs`. Compare decoded member names: `"version"` and `"\u0076ersion"`
are duplicates. Booleans are not integers; nonfinite tokens such as `NaN` and
`Infinity` are invalid JSON. [`examples/invalid.json`](examples/invalid.json)
contains named cases whose `json` strings are raw wire text to reject.

## PCM and matching

Each digest hashes exactly 8000 signed 16-bit little-endian mono samples at
8000 Hz: 16000 raw bytes, without a header. In the reference, `before` covers
`[startMs - 1000, startMs)` and `after` covers `[endMs, endMs + 1000)`.
Both full windows must exist. Boundaries use a 10ms grid starting at sample zero
in both reference and listener. One millisecond is 8 samples or 16 bytes.

Scan the complete listener at every 80-sample offset where a full window fits,
including the last fitting window. Each anchor must match exactly once over the
entire listener, independently of the other anchor. The candidate start is the
before-window end; the candidate end is the after-window start. Require
`start <= end`. Only a positive gap produces a candidate interval `[start,end)`;
a zero gap means no break and produces no candidate. Local result order is not
prescribed; clients may sort candidates chronologically.

Missing or ambiguous anchors, reversed or overlapping anchor windows, or
overlapping positive candidate intervals cause the entire response to be
declined, without partial results. Adjacent positive intervals are allowed.
Invalid JSON or metadata, a mismatched key, any non-200 response, or unusable PCM
also yields no skip: leave playback unchanged. Never use reference timestamps
as listener times, to break a tie, or as a fallback. Search must cover the whole
listener, not just a reference-time neighborhood.

For the worked response, the reference candidate is `[2000,4000)` milliseconds.
A listener with a 1230ms prefix and a 500ms ad resolves to `[2230,2730)` instead.
Removing the ad produces no candidate, even though the reference times differ.

## Deterministic fixture

Generate each anchor with exact integer arithmetic for `i = 0..7999`:

```text
sample(i, k) = ((i*i*k + 7919*i + 31*k) % 60001) - 30000
```

Use `k=1` for before and `k=2` for after. Serialize each sample as signed PCM16LE
and hash the concatenation with SHA-256 to obtain the digests in `demo.json`.
Hash raw bytes, not text, a WAV header, or host-endian memory. The reference
concatenates 1s of zero samples, before, a 2s silent ad, and after. Only the anchor
windows are constrained by the digests; other audio is arbitrary.

[`examples/matching.json`](examples/matching.json) uses unchanged `demo.json`
metadata; its `response` path is relative to the vector file. Construct each
listener as `silence(prefixMs) || anchor(1) || silence(adMs) || anchor(2)`.
Silence durations are milliseconds; `resolvedMs` lists nonempty candidate
intervals as `[startMs, endMs]` pairs, or `[]` when there is no break. All fixture
audio is synthetic.

## Limits

V0 defines no decoding, resampling, channel mixing, transcoding tolerance, fuzzy
matching, or streaming guarantee. The caller must supply the correct raw PCM
format; bytes alone cannot reveal a wrong sample-rate label. No throughput or
real-podcast accuracy claim is made. Hash matches establish the exact-window
condition, not ad classification, content authenticity, or permission to skip.
