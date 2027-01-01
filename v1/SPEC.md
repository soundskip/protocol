# Soundskip v1 experimental specification

V1 defines portable episode identity and exact audio anchors for local matching.
It is an experimental contract for library and app developers, not a stable
release or a production skip policy. [V0](../SPEC.md) remains unchanged.
This document is authoritative; the [JSON Schema](segment-response.schema.json)
and [OpenAPI description](openapi.json) cannot express every rule below.

## Scope and trust

Audio stays on the listener's device. A service receives an episode key and
returns annotations; a client resolves those annotations against its own audio.
A successful match identifies a candidate interval. The client decides whether
to skip it. Matching proves neither ad classification nor content authenticity.

Keep these concepts separate:

- An **annotation** asserts a sponsor segment in a reference rendition, with
  reference timestamps and exact anchors. The GET response carries annotations.
- An **observation** records a contributor's claim or local measurement. It may
  contain private provenance and must not be treated as a resolved annotation
  merely because it was submitted. The shared playback contract defines no
  observation wire format.
- A **resolution** is a listener-local result after validating the complete
  response and finding its anchors. It contains listener positions, not copied
  reference positions. A service's reviewed annotation document and a local
  resolution have different trust and time coordinates.

This contract grants no community data license or right to collect or publish
podcast data. Keep write services private to invited participants using their
own authorized synthetic annotations until consent and licensing decisions are
explicit. No public service launch, public evidence export, or audio upload is
part of this experimental contract. Existing repository licensing is unchanged.
The optional [community](community/SPEC.md) and
[distribution](distribution/SPEC.md) profiles define contributor APIs and
snapshot publication separately. Their stricter publication acceptance rules do
not narrow generic playback-wire acceptance.

## Identity

Use SHA-256 and encode its 32-byte output as 64 lowercase hexadecimal ASCII
characters. Hash the exact byte concatenations below. `NUL` means the single
byte `00`, not the characters `\\0` or an escaped JSON spelling.

```text
podcastKey = hex(SHA256(UTF8("soundskip:podcast:1") || NUL ||
                        UTF8(kind) || NUL || UTF8(podcastIdentifier)))
episodeKey = hex(SHA256(UTF8("soundskip:episode:1") || NUL ||
                        ASCII(podcastKey) || NUL || UTF8(episodeGuid)))
renditionId = hex(SHA256(entire local file bytes))
```

`kind` is exactly `guid` or `feed`. `podcastIdentifier` and `episodeGuid` must
be nonempty valid UTF-8, contain no U+0000, and each occupy at most 4096 UTF-8
bytes. Reject malformed UTF-8 and unpaired surrogates instead of replacing
them. Apply no trimming, URL normalization, Unicode normalization, case
folding, percent decoding, or redirect substitution. Leading/trailing spaces
and canonically equivalent Unicode spellings produce distinct identities.
`podcastKey` in the episode preimage is its 64-byte lowercase hexadecimal
spelling, not the 32 raw digest bytes.

Prefer the exact publisher `podcast:guid` when available (`kind=guid`).
Otherwise use the publisher's feed URL (`kind=feed`) and preserve that original
identifier across redirects. Never use a private or tokenized feed URL. Use the
exact RSS item GUID as `episodeGuid`, including when RSS marks it as a URL.
Do not derive a substitute from a title, enclosure URL, date, or file hash when
the GUID is absent. V1 identity is unavailable in that case.

A local identity result contains `podcastKey`, `episodeKey`, and optionally
`renditionId`; [identity vectors](examples/identity.json) define the byte-level
examples. A rendition ID distinguishes whole-file bytes and is never required
for the GET lookup. It is optional local information, not a public lookup field.
Do not send it or private feed identifiers merely to retrieve annotations.

### Migration limitations

V0 keys are opaque. V1 cannot infer their identity or map them automatically.
Changing a podcast identifier, switching `feed` to `guid`, editing an RSS item
GUID, or changing any input bytes creates a different key. A redirect, matching
title, shared enclosure, matching anchor, or equal rendition ID is not proof
that keys are aliases. Re-encoding or retagging a file changes its rendition ID
without necessarily changing its episode key.

Migrate only through explicit aliases from a separately trusted source. V1
defines no alias endpoint, alias signature, merge heuristic, or mechanism to
prove that two publisher identifiers name the same episode. Keep old keys
available where needed; never silently rewrite them or claim migration is
lossless. Hashing identifiers does not make guessable identifiers private.

## HTTP contract

```text
GET /v1/episodes/{episodeKey}/segments
```

The key matches the entire pattern `[0-9a-f]{64}`. A known key returns
`200 application/json`; an unknown valid key returns `404`. Reject an invalid
key; its HTTP status is unspecified. The response key must equal the requested
key. No error-body format, write endpoint, authentication method, or public
service base URL is defined here.

## Response validation

A response has exactly `version`, `episodeKey`, and `segments`. Version is the
literal JSON integer token `1`. Segments is an array, possibly empty and in any
order. Each segment has exactly these fields:

```text
category   "sponsor"
startMs    integer reference start
endMs      integer reference end
algorithm  "pcm8k-sha256-v0" or "mp3-frames-sha256-v1"
before     lowercase 64-character hexadecimal SHA-256 digest
after      lowercase 64-character hexadecimal SHA-256 digest
```

Every nonempty document uses one algorithm throughout. An empty document has
no algorithm. Additional fields at any object depth are invalid.

Wire JSON must be valid UTF-8 without a BOM. Reject duplicate decoded member
names at every depth before a parser discards them: `"version"` and
`"\u0076ersion"` are duplicates. All numeric tokens must use integer spelling;
reject fractional and exponent tokens even when mathematically integral.
Booleans are not integers. Nonfinite tokens are invalid JSON. Reject negative
zero, a version other than literal `1`, an invalid key or digest, unsupported
categories or algorithms, mixed algorithms, and `endMs <= startMs`.

PCM segments retain all [v0 PCM rules](../SPEC.md#pcm-and-matching), including
`1000 <= startMs < endMs <= 86400000` and the 10ms reference grid. Only the
version and episode-key rules change. MP3 segments require
`1 <= startMs < endMs <= 86400000`, with no 10ms grid. Their reference timestamps
must correspond to frame boundaries as defined below. Wire validation alone
cannot check alignment without the reference file.

## MP3 anchors

`mp3-frames-sha256-v1` operates on whole consecutive raw MPEG-1 Layer III
frames. Parse a contiguous MPEG audio stream with a constant sample rate;
MPEG-2, MPEG-2.5, other layers, invalid or truncated frames, reserved header
values, and free-format bitrate are unsupported. Standard MPEG-1 Layer III
sample rates are 32000, 44100, and 48000 Hz. Bitrate and padding may vary.
A frame includes its four-byte header, any CRC bytes, side information, and
main data. Its byte length is `floor(144 * bitrateBitsPerSecond / sampleRate)
+ paddingBit`. Preserve every byte; never decode, re-encode, or strip frame
headers before hashing.

Exclude metadata tags from the frame sequence and its clock. A parser may
support well-formed leading ID3v2 and trailing ID3v1 tags; it must decline
unsupported wrappers or unaccounted bytes rather than resynchronize by guessing
through arbitrary data. Reject streams containing Xing, Info, or VBRI seek
headers; those variants need a separately agreed contract. Inspect every
frame, not just the first. Number byte offsets from the frame's first sync
byte. Let `c` be 2 when the protection bit indicates a CRC and 0 otherwise,
and let `s` be 17 for mono and 32 for all other channel modes. Reject a frame
with the exact four ASCII bytes `Xing` or `Info` at offset `4+s` or `4+s+c`,
or `VBRI` at offset `36` or `36+c`. These encoder-header conventions are not
MPEG-defined metadata. Inspect both CRC-offset conventions conservatively;
a signature at a checked offset is sufficient to decline the stream. The
same bytes at other offsets do not trigger this rule. Do not treat a rejected
seek-header frame as an ordinary anchor or timing frame.

Number the audio frames from zero. For sample rate `r`, the boundary before
frame `i` is:

```text
boundaryMs(i) = floor(i * 1152 * 1000 / r)
```

Use exact integer arithmetic. This is the encoded frame clock, including
encoder delay and padding. It is not a decoded player's gapless presentation
time. Do not subtract delay or padding. If a user supplies milliseconds for
marking, require equality to a boundary; never round a requested mark to a
nearby frame. A marking tool may accept frame indices directly.

For reference start frame `s` and end frame `e`, require `s < e`, at least eight
frames before `s`, and eight frames at or after `e`:

```text
startMs = boundaryMs(s)
endMs   = boundaryMs(e)
before  = hex(SHA256(frame[s-8] || ... || frame[s-1]))
after   = hex(SHA256(frame[e]   || ... || frame[e+7]))
```

Anchors may span a bit reservoir dependency: hashing compares compressed bytes
and does not require each anchor to decode in isolation. Producers must verify
each anchor is unique over the complete reference frame sequence and decline
ambiguous or unusable references. Full windows, their order, and the segment
bounds must be valid before publication.

## Local resolution

Validate the entire response and requested key before using any segment.
For MP3, parse the complete listener under the same rules. Hash every sequence
of eight consecutive frames, including the last fitting sequence. Each
`before` and `after` digest must match exactly once over the complete listener,
independently of the other anchor. Do not limit search to reference times.

If the before match starts at frame `b` and the after match at frame `a`, the
candidate boundaries are frames `b+8` and `a`. Require `b+8 <= a`; overlap or
reversed anchors invalidate the entire response. A positive gap produces
`[boundaryMs(b+8), boundaryMs(a))`. A zero gap means the ad was omitted and
produces no candidate. Do not fill this gap using the reference duration.

Resolve all segments before returning candidates. Missing or ambiguous anchors,
reversed or overlapping anchor windows, overlapping positive candidate
intervals, invalid metadata, a mismatched key, unsupported input, or any
non-200 response yields no skip for the entire response. Adjacent intervals
are allowed. No partial results or reference-timestamp fallback are permitted.
Order of annotations and returned candidates is unspecified; clients may sort
local candidates. An empty valid document resolves to no candidates.

For PCM, use the unchanged v0 full-listener search, ambiguity, order, overlap,
and no-fill rules. Neither algorithm specifies fuzzy matching, transcoding
invariance, a streaming guarantee, or real-podcast accuracy. A client may
always leave playback unchanged.

## Conformance

[Identity vectors](examples/identity.json), [MP3 vectors](examples/mp3.json),
[PCM response](examples/pcm.json), [MP3 response](examples/mp3-response.json),
and [invalid wire cases](examples/invalid.json) are cross-implementation inputs.
All audio bytes are constructed synthetically; no audio files are checked in.
The MP3 vector file gives the exact deterministic construction and expected
anchor digests, including changed-ad, omitted-ad, ambiguous, missing, reversed,
and overlapping cases. Recompute the bytes rather than treating expected
hashes as an independent source of truth.

Schema checks cover structure. Implementations must additionally check raw
JSON token rules, homogeneous algorithms, increasing times within each segment,
reference frame alignment when marking, and local matching semantics. Verify the
shared vectors in implementation test suites; this repository contains contracts
and examples, not an audio matching implementation or a conformance harness.
