# Soundskip protocol

Contracts for locating podcast sponsor segments with exact local audio anchors.

Library and app developers can implement the unchanged [v0 PCM contract](SPEC.md)
or the [experimental v1 contract](v1/SPEC.md), which adds portable episode
identity and compressed MP3 frame anchors. Audio stays local. These drafts do
not promise fuzzy matching, transcoding tolerance, or production skip accuracy.

## Experimental v1

Start with the [v1 specification](v1/SPEC.md) for identity, reference annotations,
and listener-local matching. Use the [JSON Schema](v1/segment-response.schema.json)
and [read OpenAPI](v1/openapi.json) with the synthetic
[identity](v1/examples/identity.json), [PCM](v1/examples/pcm.json),
[MP3](v1/examples/mp3.json), and [invalid wire](v1/examples/invalid.json) fixtures.

Optional profiles cover publication without changing the shared playback wire:

- [Community](v1/community/SPEC.md): private-alpha contributor writes and
  publication policy; [write OpenAPI](v1/community/openapi.json).
- [Distribution](v1/distribution/SPEC.md): immutable snapshots and read-only
  mirrors; [pointer](v1/distribution/current.schema.json),
  [manifest](v1/distribution/manifest.schema.json), and
  [changes](v1/distribution/changes.schema.json) schemas, with a
  [snapshot fixture](v1/distribution/examples/current.json).

A playback client or mirror need not support writes. No public service is
launched by these contracts; write participation stays private pending consent
and licensing. For runnable clients and local services, see the
[SDK](https://github.com/soundskip/sdk) and
[server](https://github.com/soundskip/server).

## V0

The unchanged [v0 specification](SPEC.md) defines the PCM wire and matching rules.
Its machine-readable references are the [JSON Schema](segment-response.schema.json)
and [OpenAPI 3.1](openapi.json), with synthetic [response](examples/demo.json),
[invalid wire](examples/invalid.json), and [matching](examples/matching.json)
fixtures.

## Request v0 segments

```text
GET /v0/episodes/{episodeKey}/segments
```

Choose the base URL of a running annotation service. For example, if a service
serves the demo fixture at `http://127.0.0.1:8080`:

```sh
SOUNDSKIP_BASE_URL=http://127.0.0.1:8080
curl --fail-with-body -H 'Accept: application/json' \
  "$SOUNDSKIP_BASE_URL/v0/episodes/demo/segments"
```

A known key returns `200 application/json` with the shape in
[`examples/demo.json`](examples/demo.json); an unknown valid key returns `404`.
Keys are opaque ASCII strings matching `[a-z0-9][a-z0-9_-]{0,63}`.
Validate the whole response, then resolve its anchors against local PCM using
[the v0 rules](SPEC.md#pcm-and-matching). Reference timestamps are never a
fallback. A valid match identifies a candidate interval; the client decides
whether to skip it.

## License

The specification, documentation, schemas, OpenAPI description, and examples are
licensed under [Creative Commons Attribution 4.0 International](LICENSE)
(`CC-BY-4.0`). Attribution: **Soundskip contributors**,
[Soundskip protocol](https://github.com/soundskip/protocol).
