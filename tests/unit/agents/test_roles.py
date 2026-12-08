"""The roles file: providers and per-role settings (ADR 0034, 0035)."""

import pytest
import yaml

from tabletop_gm.agents.roles import ROLES_FILE, BadRoles, load_roles
from tests.conftest import ROOT


def test_the_roles_file_configures_the_m3_roles():
    roles = load_roles(ROOT / ROLES_FILE)

    assert set(roles.roles) == {"interpreter", "roleplay", "narrator"}
    assert roles.role("interpreter").temperature == 0
    assert all(r.provider in roles.providers for r in roles.roles.values())


def write(tmp_path, change) -> object:
    data = yaml.safe_load((ROOT / ROLES_FILE).read_text())
    change(data)
    path = tmp_path / "roles.yaml"
    path.write_text(yaml.safe_dump(data))
    return path


def test_an_unknown_role_fails_at_load_naming_the_file(tmp_path):
    path = write(
        tmp_path,
        lambda d: d["roles"].update(oracle=d["roles"]["narrator"]),
    )

    with pytest.raises(BadRoles, match=rf"{path}: unknown role 'oracle'"):
        load_roles(path)


def test_an_unknown_provider_fails_at_load_naming_the_file(tmp_path):
    path = write(
        tmp_path,
        lambda d: d["roles"]["narrator"].update(provider="openai"),
    )

    with pytest.raises(BadRoles, match=rf"{path}: .*unknown provider"):
        load_roles(path)


def test_a_provider_of_an_unknown_type_fails_naming_the_file(tmp_path):
    path = write(
        tmp_path,
        lambda d: d["providers"]["zhipu"].update(type="carrier_pigeon"),
    )

    with pytest.raises(BadRoles, match=str(path)):
        load_roles(path)


def test_the_roles_file_holds_no_key():
    text = (ROOT / ROLES_FILE).read_text()

    assert "key_env" in text and "sk-" not in text and "Bearer" not in text
