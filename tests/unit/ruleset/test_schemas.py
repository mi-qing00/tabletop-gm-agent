import json

import jsonschema
import pytest
import yaml

from tabletop_gm.ruleset.schemas import (
    SCHEMA_DIR,
    content_schemas,
    stale_schemas,
    write_schemas,
)
from tests.conftest import ROOT


def test_committed_schemas_match_the_models():
    stale = stale_schemas(ROOT / SCHEMA_DIR, ROOT / "content")
    assert stale == [], (
        f"schemas/ is out of date ({stale}); run "
        "`uv run python -m tabletop_gm.ruleset.schemas`"
    )


def test_a_changed_model_makes_a_schema_stale(tmp_path):
    write_schemas(tmp_path)
    entity = tmp_path / "entity.json"
    schema = json.loads(entity.read_text())
    schema["properties"]["level"] = {"type": "integer"}
    entity.write_text(json.dumps(schema))

    assert stale_schemas(tmp_path) == ["entity.json"]


def test_missing_and_leftover_files_are_stale(tmp_path):
    write_schemas(tmp_path)
    (tmp_path / "tags.json").unlink()
    (tmp_path / "old.json").write_text("{}")

    assert stale_schemas(tmp_path) == ["old.json", "tags.json"]


def test_every_content_file_has_a_schema():
    assert set(content_schemas(ROOT / "content")) == {
        "basic/entity.json",
        "basic/template.json",
        "ruleset.json",
        "abilities.json",
        "command.json",
        "difficulty.json",
        "skills.json",
        "tags.json",
        "labels.json",
        "world.json",
        "entity.json",
        "template.json",
        "modes.json",
        "policies.json",
    }


def schema(name: str) -> dict:
    return json.loads((ROOT / SCHEMA_DIR / name).read_text())


ODO = ROOT / "content/worlds/thornfield/entities/odo.yaml"


def test_a_rulesets_schema_accepts_its_modules_fields():
    odo = yaml.safe_load(ODO.read_text())
    assert "facts" in odo and "disclose" in odo

    jsonschema.validate(odo, schema("basic/entity.json"))


def test_the_plain_schema_refuses_module_fields():
    odo = yaml.safe_load(ODO.read_text())

    with pytest.raises(jsonschema.ValidationError, match="facts"):
        jsonschema.validate(odo, schema("entity.json"))
