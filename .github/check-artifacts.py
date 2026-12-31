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

v1_schema = load("v1/segment-response.schema.json")
Draft202012Validator.check_schema(v1_schema)
v1_validator = Draft202012Validator(v1_schema)
v1_api = load("v1/openapi.json")
assert v1_api["openapi"].startswith("3.1.")
v1_operation = v1_api["paths"]["/v1/episodes/{episodeKey}/segments"]["get"]
assert v1_operation["parameters"][0]["schema"]["$ref"] == "./segment-response.schema.json#/properties/episodeKey"
v1_response = v1_operation["responses"]["200"]["content"]["application/json"]
assert v1_response["schema"] == {"$ref": "./segment-response.schema.json"}
for example in v1_response["examples"].values():
    v1_validator.validate(load(Path("v1") / example["externalValue"]))
