# Experimental v1 distribution profile

This optional profile distributes immutable generations of accepted [v1 reference-annotation documents](../SPEC.md). A read-only mirror needs an upstream URL and local storage, not a database or the [community write profile](../community/SPEC.md). v0 remains unchanged. This profile authorizes no public contribution launch, private evidence export, or community data license grant. Private-alpha inputs remain invited participants' own authorized synthetic annotations.

## HTTP paths

Resolve these paths relative to a configured base URL, preserving its optional prefix:

| Path | Content |
| --- | --- |
| `current.json` | Mutable active-generation pointer; [schema](current.schema.json) |
| `snapshots/{snapshot}/manifest.json` | Complete inventory; [schema](manifest.schema.json) |
| `snapshots/{snapshot}/changes.json` | Direct-parent delta and tombstones; [schema](changes.schema.json) |
| `snapshots/{snapshot}/documents/{episodeKey}.json` | Original published reference-annotation bytes; [shared schema](../segment-response.schema.json) |
| `v1/episodes/{episodeKey}/segments` | Original document bytes from the active generation, or 404 |

Servers support GET and HEAD only. There are no listing/query APIs or upstream-supplied URLs. All metadata uses `format: "soundskip-distribution-v1"`; documents retain their shared v1 shape without a `format` field. Reject unknown/duplicate decoded fields, trailing JSON, invalid UTF-8, missing required fields, and null arrays. Metadata number fields use integer JSON tokens. Enforce the semantic checks below as well as JSON Schema; Schema alone cannot validate raw token forms, byte lengths, ordering, or cross-file links.

## Digests and generations

`sha256`, `manifestSha256`, and `changesSha256` are lowercase 64-character hexadecimal SHA-256 digests of exact file bytes. Whitespace and final newlines count; do not parse/reserialize before hashing. Every `size`, `manifestSize`, and `changesSize` is the exact byte count, not a character count. Episode keys are lowercase 64-character hexadecimal values.

Revisions are integers in 1..9007199254740991. A snapshot ID is the decimal revision without leading zeroes, a hyphen, and the manifest digest. In `current.json`, the ID's revision and digest must equal `revision` and `manifestSha256`. The referenced manifest must match `manifestSize`, its digest, and that revision. A manifest links to `changes.json` by `changesSha256` and `changesSize`; changes must carry the same revision and parent as the manifest.

The initial generation has revision 1 and `parent: ""` in both manifest and changes. Later generations name the direct preceding snapshot, whose revision is exactly one less. The parent digest identifies the actual predecessor, not an arbitrary same-revision generation. Revisions never roll back within one upstream binding. An equal revision with a different digest is an error; an equal revision with identical content is an idempotent refresh.

The manifest's `entries` is the complete current inventory. Each entry has `episodeKey`, `sha256`, and `size`. Entries and change `upserts` are strictly ascending by episode key and unique by key, even when entry digests differ. Every document key must match its path and the validated JSON `episodeKey`. Total document bytes are at most 256 MiB; there are at most 10,000 entries, at most 1 MiB per document, and at most 8 MiB per metadata file, including the pointer. Empty or malformed files fail closed. All documents pass strict shared v1 validation, including homogeneous algorithms and valid per-segment bounds. This distribution profile additionally requires ordered, nonoverlapping reference times and no anchor digest reused anywhere, including cross-role reuse or `before == after`. Empty segment arrays remain valid here, unlike community submissions. Generic v1 permits arbitrary segment order, so this optional profile can reject a generic-valid document. Producers must satisfy the publication profile before capture; mirrors preserve accepted publication bytes. These reference-time restrictions are publication acceptance rules, not resolved listener-interval rules. Clients must resolve anchors against the complete local rendition and apply shared v1 matching rules before deriving skip intervals; reference timestamps are never a fallback. Distribution integrity does not establish an audio match.

Changes describe exactly the difference from the direct parent. `upserts` contains all and only new or byte-changed documents, with entries identical to the new manifest. `deletes` contains all and only removed episode keys, strictly ascending and unique. A tombstone key must not remain in the new manifest or overlap an upsert. Initial changes upsert the entire inventory and delete nothing. Empty inventories, upserts, and deletes use `[]`.

## Mirror activation

1. Fetch and validate the bounded pointer, then its exact immutable manifest and changes. Construct paths locally from validated IDs; never follow redirects or upstream-provided URLs.
2. Compare the incoming revision and parent with the verified active local snapshot before choosing an incremental or full fetch. If `next.revision == old.revision + 1`, `next.parent` must equal `old.snapshot`; a mismatch always fails, even if the claimed parent is unavailable or pruned. Full-snapshot recovery must not bypass this check. For a valid direct successor, apply changes to the old inventory, reusing only verified unchanged local bytes. Check that the resulting inventory equals the full new manifest and verify the exact delta against both inventories. If revisions were skipped, fetch the full current snapshot rather than replaying an unbounded chain. A fresh mirror or one recovering across skipped revisions cannot prove the historical delta without the direct parent; it must still validate changes against the current manifest and verify the entire current inventory.
3. Download missing documents with bounded requests, timeouts, and retries. Check each exact size, digest, key, and shared v1 document. Enforce aggregate caps before activating anything.
4. Stage a complete generation, fsync files/directories, and rename it into place. Verify an existing target generation rather than overwriting it. Atomically replace and fsync `current.json` only after the immutable generation is complete. Readers pin one pointer per request.

On any error, keep the prior active pointer. A new pointer can become visible before referenced objects even when an uploader sends it last. Retry boundedly and retain the old generation until all objects verify. Recurring sync attempts again at its configured interval. A first-time mirror with no valid generation must not serve partial coverage.

Use trusted HTTPS upstreams; loopback HTTP is allowed for local tests. Hashes provide integrity relative to the selected pointer, not publisher authentication or signatures. Do not forward caller credentials. Bind a mirror root to one canonical configured upstream URL and reject reuse with a different origin; independent hosts do not implicitly share a revision cursor.

## Publication and retention

Snapshot capture accepts a flat source directory of regular `{episodeKey}.json` files only. Reject symlinks and unsupported entries, and check every filename against the shared validator's returned key. Capture and community writers exclusively acquire `.soundskip-publish.lock` using `mkdir` mode 0700 in that directory across capture, multi-file updates, and removals. The source must be writable. Ignore only this reserved control entry; always release it on normal and error returns. Fail/retry if it exists. Per-file atomic rename alone does not guarantee a multi-file snapshot; a second scan also detects ordinary noncooperating changes.

While holding the lock, community writers stage `.publish-<32 lowercase hex nonce>` files in the source directory, fsync them, atomically rename to `{episodeKey}.json`, and fsync the source directory; cleanup precedes lock release. Deletions use the same lock and directory fsync. A crash can leave locks or staging files. Stop all relevant writers/captures, establish that no owner remains, inspect interrupted work, and remove orphan staging files and the empty lock before recovery. Never automatically remove a presumed stale lock. Independent databases must not publish to one source directory.

Local publishers and mirrors also serialize writers with one distribution-root lock. Failed staging is removed; crash leftovers stay ignored until operator cleanup with writers stopped. Existing corrupt/incomplete immutable targets require operator recovery or a fresh root. Generation caps, local storage slots, and pruning procedures are implementation policy, not wire requirements; document them with the implementation. Retention must account for cached or in-flight pointers that can still reference history.

Uploaders preserve bytes, copy the complete current generation and pointer, and retain referenced historical generations according to their cache policy. Never replace an immutable snapshot's files with different bytes. Playback edges should resolve the active generation. An optional flat playback export must propagate deletions but cannot claim the atomicity of this snapshot profile.

## Public scope

Distributed documents contain only the shared v1 fields: version, derived episode key, and segment category, reference times, algorithm, and anchor digests. Metadata exposes coverage membership/removals, revisions/parents, sizes, and content digests. A tombstone removes active coverage; it does not erase retained historical generations or caches. Operators must account for that history when handling removals.

Contributor/observation IDs, source GUIDs, private/tokenized feed URLs, local rendition IDs/file hashes, credentials/invitations, trust state, raw observations, votes/reports, moderation reasons/audits, and audio never enter snapshots, deltas, or playback exports. Derived keys and anchor hashes are public lookup/matching material, not a promise of anonymity. Publication requires a separate consent decision; this protocol's license grants no rights to community data.

## Example

[`examples/current.json`](examples/current.json) selects revision 2 of a self-contained synthetic fixture. The retained revision 1 contains the shared PCM example; its initial changes upsert that document. Revision 2 has an empty inventory and a deletion tombstone for that key. Both generations include real exact-byte digests and sizes, and the second names the first as parent. The document is a protocol fixture, not collected community evidence. Its anchors still require local matching before playback skips.

Changing any fixture byte requires recomputing dependent digests and snapshot directory names. Snapshot directories, rather than illustrative placeholder hashes, are the machine-readable examples.
