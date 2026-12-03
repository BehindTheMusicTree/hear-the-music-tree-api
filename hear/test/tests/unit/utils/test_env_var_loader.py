import json
from uuid import uuid4

import pytest

from hear.utils import env_var_loader
from hear.utils.json_utils import UUIDJSONEncoder, transform_uuids
from hear.utils.utils import mask_oauth_client_id, print_file_status

VAR = "HEAR_TEST_ENV_VAR"


@pytest.mark.parametrize("value", [None, ""])
def test_missing_required_string_then_os_error(monkeypatch, value):
    monkeypatch.delenv(VAR, raising=False)
    if value is not None:
        monkeypatch.setenv(VAR, value)
    with pytest.raises(OSError, match="must be set"):
        env_var_loader.load_required_str_env_var(VAR)


@pytest.mark.parametrize("options", [{}, {"must_print_value": False}, {"silent": True}])
def test_present_required_string_then_returned(monkeypatch, options):
    monkeypatch.setenv(VAR, "value")
    assert env_var_loader.load_required_str_env_var(VAR, **options) == "value"


@pytest.mark.parametrize("raw, expected", [('"quoted"', "quoted"), ("plain", "plain")])
def test_secret_then_surrounding_quotes_removed(monkeypatch, raw, expected):
    monkeypatch.setenv(VAR, raw)
    assert env_var_loader.load_required_secret_env_var(VAR) == expected
    assert env_var_loader.load_optional_secret_env_var(VAR) == expected


def test_missing_optional_then_default(monkeypatch):
    monkeypatch.delenv(VAR, raising=False)
    assert env_var_loader.load_optional_str_env_var(VAR, "default") == "default"


@pytest.mark.parametrize("raw, expected", [("true", True), (" FALSE ", False)])
def test_boolean_then_parsed(monkeypatch, raw, expected):
    monkeypatch.setenv(VAR, raw)
    assert env_var_loader.load_required_bool_env_var(VAR) is expected


@pytest.mark.parametrize("raw", ["", "yes"])
def test_invalid_boolean_then_os_error(monkeypatch, raw):
    monkeypatch.setenv(VAR, raw)
    with pytest.raises(OSError, match="must be"):
        env_var_loader.load_required_bool_env_var(VAR)


def test_non_integer_then_os_error(monkeypatch):
    monkeypatch.setenv(VAR, "abc")
    with pytest.raises(OSError, match="must be an integer"):
        env_var_loader.load_required_int_env_var(VAR)


def test_missing_path_then_os_error(monkeypatch, tmp_path):
    monkeypatch.setenv(VAR, str(tmp_path / "absent"))
    with pytest.raises(OSError, match="does not exist"):
        env_var_loader.load_required_path_env_var(VAR)


def test_env_file_then_variables_loaded(monkeypatch, tmp_path):
    monkeypatch.setenv(VAR, "previous")
    monkeypatch.delenv(VAR)
    env_file = tmp_path / ".env"
    env_file.write_text(f"{VAR}=loaded\n")
    env_var_loader.load_env_vars_from_file_if_exists(env_file)
    assert env_var_loader.load_optional_str_env_var(VAR) == "loaded"


def test_missing_env_file_then_reported(tmp_path, capsys):
    env_var_loader.load_env_vars_from_file_if_exists(tmp_path / "absent")
    assert "No env file" in capsys.readouterr().out


def test_nested_uuids_then_stringified():
    value = uuid4()
    data = {"a": value, "b": [value, {"c": value}], "d": 1}
    assert transform_uuids(data) == {"a": str(value), "b": [str(value), {"c": str(value)}], "d": 1}
    assert transform_uuids(value) == str(value)


def test_encoder_with_uuid_then_string():
    value = uuid4()
    assert json.dumps(value, cls=UUIDJSONEncoder) == f'"{value}"'


def test_encoder_with_unsupported_type_then_type_error():
    with pytest.raises(TypeError):
        json.dumps(object(), cls=UUIDJSONEncoder)


@pytest.mark.parametrize("value, expected", [("short", "***"), ("abcdefghij", "abcd…ghij")])
def test_client_id_then_masked(value, expected):
    assert mask_oauth_client_id(value) == expected


@pytest.mark.parametrize("closed, expected", [(True, "CLOSED"), (False, "OPEN")])
def test_file_status_then_printed(tmp_path, capsys, closed, expected):
    file = (tmp_path / "f").open("w")
    if closed:
        file.close()
    print_file_status(file)
    file.close()
    assert expected in capsys.readouterr().out


def test_object_without_closed_flag_then_status_unknown(capsys):
    print_file_status(object())
    assert "cannot be determined" in capsys.readouterr().out
