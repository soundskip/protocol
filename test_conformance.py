import contextlib
import copy
import hashlib
import io
import json
import struct
import unittest

import conformance as c

try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None

RAW = (c.ROOT / "examples/demo.json").read_text(encoding="utf-8")
DOCUMENT = c.load_response(RAW, "demo")


def invalid_values():
    cases = [(f"root={value!r}", value) for value in (None, [], False, 1)]
    for value in (None, [], False, 1):
        document = copy.deepcopy(DOCUMENT)
        document["segments"] = [value]
        cases.append((f"segment={value!r}", document))
    for field, values in {
        "version": [True, 1, "0", None],
        "episodeKey": ["", "-demo", "Demo", "demo\n", "é", "a" * 65, None],
        "segments": [None, {}, ""],
    }.items():
        for value in values:
            document = copy.deepcopy(DOCUMENT)
            document[field] = value
            cases.append((f"{field}={value!r}", document))
    for field, values in {
        "category": ["ad", None, 0],
        "algorithm": ["sha256", None, 0],
        "startMs": [True, 2000.0, "2000", None, 990, 1001, 86400010],
        "endMs": [False, 4000.0, "4000", None, 990, 4001, 86400010],
        "before": [None, "a" * 63, "a" * 65, "A" * 64, "g" * 64, "a" * 63 + "\n"],
        "after": [None, "a" * 63, "a" * 65, "A" * 64, "g" * 64, "a" * 63 + "\n"],
    }.items():
        for value in values:
            document = copy.deepcopy(DOCUMENT)
            document["segments"][0][field] = value
            cases.append((f"{field}={value!r}", document))
    for path in ((), ("segments", 0)):
        for field in list(DOCUMENT if not path else DOCUMENT["segments"][0]) + ["extra"]:
            document = copy.deepcopy(DOCUMENT)
            obj = document if not path else document["segments"][0]
            if field == "extra":
                obj[field] = 0
            else:
                del obj[field]
            cases.append((f"fields {path}: {field}", document))
    return cases


class WireTests(unittest.TestCase):
    def test_fixture_derivation_and_demo(self):
        self.assertEqual(len(c.anchor(1)), 16000)
        self.assertEqual(struct.unpack("<hh", c.anchor(1)[:4]), (-29969, -22049))
        self.assertEqual(struct.unpack("<hh", c.anchor(2)[:4]), (-29938, -22017))
        for k, field in ((1, "before"), (2, "after")):
            self.assertEqual(hashlib.sha256(c.anchor(k)).hexdigest(),
                             DOCUMENT["segments"][0][field])
        with contextlib.redirect_stdout(io.StringIO()) as output:
            c.check_demo()
        self.assertIn("shifted listener: [(2230, 2730)]", output.getvalue())

    def test_empty_and_boundary_values(self):
        for key in ("a", "0", "a" * 64, "a_b-c"):
            raw = json.dumps({"version": 0, "episodeKey": key, "segments": []})
            self.assertEqual(c.load_response(raw, key)["segments"], [])
        document = copy.deepcopy(DOCUMENT)
        document["segments"][0].update(startMs=1000, endMs=86400000)
        self.assertEqual(c.load_response(json.dumps(document), "demo"), document)

    def test_invalid_examples(self):
        cases = json.loads((c.ROOT / "examples/invalid.json").read_text())
        for case in cases:
            with self.subTest(case=case["name"]), self.assertRaises(ValueError):
                c.load_response(case["json"], "demo")

    def test_invalid_values(self):
        for name, document in invalid_values():
            with self.subTest(case=name), self.assertRaises(ValueError):
                c.load_response(json.dumps(document), "demo")

    def test_nested_duplicate_and_numeric_lexemes(self):
        for raw in (
            RAW.replace('"category":"sponsor"', '"category":"sponsor","category":"sponsor"'),
            RAW.replace('"startMs":2000', '"startMs":2000.0'),
            RAW.replace('"endMs":4000', '"endMs":4e3'),
            RAW.replace('"version":0', '"version":Infinity'),
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                c.load_response(raw, "demo")

    def test_request_key_binding(self):
        for key in ("other", "Demo", "", "demo\n", None):
            with self.subTest(key=key), self.assertRaises(ValueError):
                c.load_response(RAW, key)

    def test_non_utf8_and_bom(self):
        for raw in (RAW.encode("utf-16"), b"\xef\xbb\xbf" + RAW.encode(), b"\xff"):
            with self.subTest(raw=raw[:8]), self.assertRaises(ValueError):
                c.load_response(raw, "demo")

    def test_non_increasing_reference_interval(self):
        for end in (1000, 2000):
            document = copy.deepcopy(DOCUMENT)
            document["segments"][0]["endMs"] = end
            with self.subTest(end=end), self.assertRaises(ValueError):
                c.load_response(json.dumps(document), "demo")


class MatchingTests(unittest.TestCase):
    def test_reference_shift_changed_duration_and_zero_gap(self):
        for prefix, ad in ((1000, 2000), (1230, 500), (1000, 0), (10, 20)):
            with self.subTest(prefix=prefix, ad=ad):
                self.assertEqual(c.resolve(c.demo_pcm(ad, prefix), DOCUMENT),
                                 [(prefix + 1000, prefix + 1000 + ad)])

    def test_last_fitting_window_is_included(self):
        self.assertEqual(c.resolve(c.anchor(1) + c.anchor(2), DOCUMENT), [(1000, 1000)])

    def test_missing_anchors(self):
        for pcm in (b"", c.anchor(1), c.anchor(2), c.demo_pcm()[:-2]):
            with self.subTest(length=len(pcm)), self.assertRaises(c.Decline):
                c.resolve(pcm, DOCUMENT)

    def test_each_side_must_be_unique_globally(self):
        for extra in (c.anchor(1), c.anchor(2)):
            with self.subTest(extra=extra[:4]), self.assertRaises(c.Decline):
                c.resolve(c.demo_pcm() + bytes(16000) + extra, DOCUMENT)

    def test_sample_mutation_does_not_match(self):
        pcm = bytearray(c.demo_pcm())
        pcm[16000] ^= 1
        with self.assertRaises(c.Decline):
            c.resolve(pcm, DOCUMENT)

    def test_off_grid_does_not_match(self):
        with self.assertRaises(c.Decline):
            c.resolve(bytes(16) + c.demo_pcm(), DOCUMENT)

    def test_reversed_or_overlapping_anchor_windows(self):
        with self.assertRaises(c.Decline):
            c.resolve(c.anchor(2) + c.anchor(1), DOCUMENT)
        pcm = c.anchor(1) + c.anchor(2)
        document = copy.deepcopy(DOCUMENT)
        document["segments"][0]["after"] = hashlib.sha256(pcm[8000:24000]).hexdigest()
        with self.assertRaises(c.Decline):
            c.resolve(pcm, document)

    def test_overlap_declines_without_partial_result(self):
        document = copy.deepcopy(DOCUMENT)
        document["segments"].append(copy.deepcopy(document["segments"][0]))
        with self.assertRaises(c.Decline):
            c.resolve(c.demo_pcm(), document)

    def test_later_missing_segment_declines_without_partial_result(self):
        document = copy.deepcopy(DOCUMENT)
        second = copy.deepcopy(document["segments"][0])
        second["after"] = "0" * 64
        document["segments"].append(second)
        with self.assertRaises(c.Decline):
            c.resolve(c.demo_pcm(), document)

    def test_nonchronological_segments_and_adjacent_intervals(self):
        pcm = b"".join(c.anchor(k) for k in range(1, 6))
        document = copy.deepcopy(DOCUMENT)
        first = document["segments"][0]
        first["after"] = hashlib.sha256(c.anchor(4)).hexdigest()
        second = copy.deepcopy(first)
        second["before"] = hashlib.sha256(c.anchor(3)).hexdigest()
        second["after"] = hashlib.sha256(c.anchor(5)).hexdigest()
        document["segments"] = [second, first]
        self.assertEqual(c.resolve(pcm, document), [(3000, 4000), (1000, 3000)])

    def test_empty_metadata_and_incomplete_sample(self):
        document = c.load_response('{"version":0,"episodeKey":"demo","segments":[]}', "demo")
        self.assertEqual(c.resolve(b"", document), [])
        with self.assertRaises(c.Decline):
            c.resolve(c.demo_pcm() + b"\x00", DOCUMENT)


@unittest.skipIf(Draft202012Validator is None, "optional jsonschema package not installed")
class SchemaTests(unittest.TestCase):
    def setUp(self):
        schema = json.loads((c.ROOT / "segment-response.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        self.validator = Draft202012Validator(schema)

    def test_schema_accepts_fixture(self):
        self.validator.validate(DOCUMENT)

    def test_schema_rejects_value_errors(self):
        for name, document in invalid_values():
            if "=2000.0" in name or "=4000.0" in name:
                continue  # JSON Schema validates numeric values, not wire lexemes.
            with self.subTest(case=name):
                self.assertFalse(self.validator.is_valid(document))


if __name__ == "__main__":
    unittest.main()
