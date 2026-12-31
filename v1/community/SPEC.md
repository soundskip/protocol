# Experimental v1 community profile

This optional profile defines private-alpha contributor writes. The [OpenAPI 3.1 contract](openapi.json) describes the HTTP interface and references the shared [v1 document schema](../segment-response.schema.json). It supplements [v1 playback](../SPEC.md); it does not change v0 or require a playback server, mirror, or edge to accept writes. No capability-discovery endpoint is defined. Configure the write origin separately from any read-only origin.

Writes remain disabled unless an operator explicitly enables them. Access is limited to invited participants submitting their own authorized synthetic annotations. There is no public registration or contribution launch. Community collection and redistribution terms remain unapproved; this profile grants no license to community data.

## Requests and credentials

Use JSON over trusted HTTPS; loopback HTTP is permitted for local tests. Clients refuse redirects and never forward credentials to mirrors or other origins. Local administration provisions invitations and administrator credentials. An invitation is a single-use secret that expires after seven days. Redeeming it returns a credential once; store it privately. Credentials are independent server/database-scoped bearer secrets, stored server-side only as SHA-256 hashes. Invites grant neither trust nor administrator status.

All request fields are required and exact. Reject unknown fields, duplicate decoded member names, invalid UTF-8, and trailing JSON. Requests use `Content-Type: application/json` and are bounded to 1 MiB + 4096 bytes; the embedded document is at most 1 MiB. JSON Schema cannot check duplicate names, raw byte limits, or all shared-v1 semantic rules. Apply the strict shared validator as well as these schemas. Moderation reasons contain 1..500 UTF-8 bytes, not merely characters, and exclude U+0000. Vote values use the literal JSON number token `1` or `-1`; decimal/exponent forms such as `1.0` or `1e0` are invalid despite passing JSON Schema's integer check.

Except invitation redemption, every operation requires `Authorization: Bearer <credential>`. Private responses use `Cache-Control: no-store`. Success from a write acknowledges durable acceptance, never immediate or guaranteed public coverage.

| POST path under `/v1/community` | Request | Success |
| --- | --- | --- |
| `/credentials` | `invite` | 201: `credential`, `contributorId` |
| `/observations` | `idempotencyKey`, `document` | 201: `observationId`; identical canonical-document replay: 200 with the same ID |
| `/votes` | `observationId`, `value` (1 or -1) | 200: `{"ok":true}` |
| `/reports` | `observationId`, `reason` (`incorrect`, `privacy`, `abuse`) | 200: `{"ok":true}` |
| `/moderation` | `observationId`, `action`, `reason` | 200: `{"ok":true}`; administrator only |

This profile narrows generic v1 acceptance: observation documents contain 1..64 breaks, ordered by nonoverlapping reference times, with one algorithm and no anchor digest reused anywhere (including cross-role reuse or `before == after`). Generic v1 permits empty arrays and arbitrary segment order; those permissions do not require the write profile to accept such submissions. Idempotency keys contain 1..128 printable nonspace ASCII characters and are scoped to the contributor. Reusing a key with a different canonical document returns 409. IDs are opaque private strings. A contributor has one current vote per observation and cannot self-vote. Reports are immutable per contributor/observation; duplicate reports and unchanged votes are no-ops. Moderation actions are `hide`, `restore`, `dismiss-reports`, and `restore-reports`. Each action appends a private audit record. A fresh independent report still needs review after earlier reports are dismissed.

Errors have JSON shape `{"error":"..."}`. Codes are 400 invalid request, 401 unauthorized, 403 forbidden, 404 missing target, 405 wrong method, 409 idempotency conflict, 429 quota, and 503 unavailable. Error strings are not stable machine codes. A 429 can include `Retry-After` in seconds. Public playback errors remain ordinary HTTP text and are outside this private error schema.

## Publication and privacy

Only complete resolved v1 documents cross into the [distribution profile](../distribution/SPEC.md). Public fields are exactly `version`, `episodeKey`, and `segments`; each segment has `category`, reference `startMs`/`endMs`, `algorithm`, `before`, and `after`. Distribution also exposes revision/parent identifiers, episode-key membership and removals, byte sizes, and content digests. These reveal coverage and its history; they are not an anonymity guarantee.

Never distribute contributor or observation IDs, invitations, credentials, votes, reports, moderation reasons/audits, trust state, raw observations, audio, local file hashes/rendition IDs, source GUIDs, or private/tokenized feed URLs. Public lookup requires only a derived episode key. A hash does not make private evidence safe to export.

Publication requires at least two distinct active trusted contributors agreeing on `algorithm` + `before` + `after`; reference times come from the earliest trusted supporting observation. Duplicate submissions by one contributor add no support. Trusted conflicting overlap, shared anchors (including cross-role), a trusted negative vote, or an unresolved trusted report suppress affected candidates. Unsupported trusted conflicts also suppress. Untrusted activity stays private and cannot manufacture publication or automatic suppression. Mixed accepted algorithms withhold the whole document; unconflicted breaks can publish independently. Operators grant/revoke trust and disable/restore contributors locally. There is no automatic reputation promotion or single-contributor bootstrap.

The private-alpha limits are 20 new submissions per contributor per UTC day, 100 changed votes plus new reports per contributor per UTC day, and 100 moderation actions per administrator per UTC day. An episode holds at most 256 observations; an observation holds at most 64 breaks. More than 256 distinct trusted candidate breaks withholds the episode. The HTTP service permits 120 writes per minute globally and 16 concurrent slots. No-op replays do not consume daily mutation quotas. These limits do not establish public anti-Sybil protection.

A publication directory contains only `{episodeKey}.json` resolved documents. Writers serialize publication and use the same `.soundskip-publish.lock` transaction boundary as snapshot capture, including removals. Playback reads need no database: `GET /v1/episodes/{episodeKey}/segments` returns the current document, 404 for absent coverage, or 503 for corrupt, symlinked, or oversized files, with `Cache-Control: no-store` in this community profile. Mirrors may apply their own read-cache policy without implementing this write profile.
