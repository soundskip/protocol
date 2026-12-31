# Soundskip protocol

Contracts for locating podcast sponsor segments with exact local audio anchors.

Library and app developers can implement the unchanged [v0 PCM contract](SPEC.md)
or the [experimental v1 contract](v1/SPEC.md), which adds portable episode
identity and compressed MP3 frame anchors. Audio stays local. These drafts do
not promise fuzzy matching, transcoding tolerance, or production skip accuracy.

## [Read the v0 specification](SPEC.md)

- [Human specification](SPEC.md): authoritative wire format and matching rules.
- [JSON Schema](segment-response.schema.json): response structure, Draft 2020-12.
- [Examples](examples/): [response](examples/demo.json),
  [invalid wire JSON](examples/invalid.json), and
  [matching vectors](examples/matching.json).
- [OpenAPI 3.1](openapi.json): machine-readable HTTP description.

## Experimental v1

Start with the [v1 specification](v1/SPEC.md). It separates annotations from
contributor observations and listener-local resolutions, and documents identity
migration limits. Machine-readable references and synthetic fixtures are in
[`v1/`](v1/): [JSON Schema](v1/segment-response.schema.json),
[OpenAPI](v1/openapi.json), [identity vectors](v1/examples/identity.json), and
[MP3 vectors](v1/examples/mp3.json). No public service is launched by this
contract; write participation stays private pending consent and licensing.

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
