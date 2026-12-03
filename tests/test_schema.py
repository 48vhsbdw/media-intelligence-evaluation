import json
from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA_FILE = Path(__file__).resolve().parents[2] / "media-intelligence/schemas/package.schema.json"


def test_s01_core_and_isolated_extension():
    schema = json.loads(SCHEMA_FILE.read_text())
    Draft202012Validator.check_schema(schema)
    core = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    timestamp = "2026-01-15T10:00:00Z"
    observation = {"id": "HashArtifact:org-a:00000000-0000-4000-8000-000000000001",
                   "type": "HashArtifact", "created_by": "org-a", "created_at": timestamp,
                   "algorithm": "sha256", "value": "ab" * 32, "calculated_at": timestamp}
    package = {"profile": "media-intelligence", "schema_version": "2.0",
               "package_id": "00000000-0000-4000-8000-000000000002", "created_at": timestamp,
               "sender": "org-a", "recipient": "org-b", "objects": [observation]}
    core.validate(package)
    assert not core.is_valid({key: value for key, value in package.items() if key != "sender"})
    assert not core.is_valid({**package, "objects": [{**observation, "unknown_field": 1}]})
    extension = deepcopy(schema)
    extension["properties"]["schema_version"]["const"] = "2.1"
    extension["properties"]["batch_label"] = {"type": "string", "minLength": 1}
    extension["required"].append("batch_label")
    Draft202012Validator.check_schema(extension)
    extended = Draft202012Validator(extension, format_checker=Draft202012Validator.FORMAT_CHECKER)
    new_version = {**package, "schema_version": "2.1"}
    assert not core.is_valid(new_version)
    assert not extended.is_valid(new_version)
    example = {**new_version, "batch_label": "synthetic"}
    extended.validate(example)
    assert not core.is_valid(example)
