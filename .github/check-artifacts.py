import json
from pathlib import Path
from jsonschema import Draft202012Validator

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
schema = load("segment-response.schema.json")
Draft202012Validator.check_schema(schema)
Draft202012Validator(schema).validate(load("examples/demo.json"))
api = load("openapi.json")
assert api["openapi"].startswith("3.1.")
operation = api["paths"]["/v0/episodes/{episodeKey}/segments"]["get"]
assert operation["parameters"][0]["schema"]["$ref"] == "./segment-response.schema.json#/properties/episodeKey"
response = operation["responses"]["200"]["content"]["application/json"]
assert response["schema"] == {"$ref": "./segment-response.schema.json"}
assert load(response["examples"]["demo"]["externalValue"]) == load("examples/demo.json")
