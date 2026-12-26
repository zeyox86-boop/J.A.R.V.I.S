import pytest

from jarvis_agent.actions import ActionError, validate


def test_valid_click():
    a = validate({"kind": "click", "args": {"x": 10, "y": 20}})
    assert a.kind == "click" and a.args == {"x": 10, "y": 20}


def test_numbers_are_coerced():
    a = validate({"kind": "click", "args": {"x": 10.0, "y": 20}})
    assert a.args["x"] == 10 and isinstance(a.args["x"], int)


def test_unknown_kind_rejected():
    with pytest.raises(ActionError, match="inconnue"):
        validate({"kind": "run_shell", "args": {"cmd": "dir"}})


def test_missing_required_argument():
    with pytest.raises(ActionError, match="obligatoire"):
        validate({"kind": "type_text", "args": {}})


def test_wrong_type_rejected():
    with pytest.raises(ActionError, match="type"):
        validate({"kind": "type_text", "args": {"text": 42}})


def test_bool_is_not_a_number():
    with pytest.raises(ActionError):
        validate({"kind": "click", "args": {"x": True, "y": 1}})


def test_wait_range():
    with pytest.raises(ActionError, match="entre 0 et 30"):
        validate({"kind": "wait", "args": {"seconds": 99}})


def test_negative_coordinates_rejected():
    with pytest.raises(ActionError, match="positives"):
        validate({"kind": "click", "args": {"x": -1, "y": 3}})


def test_hotkey_size():
    with pytest.raises(ActionError):
        validate({"kind": "hotkey", "args": {"keys": []}})
    assert validate({"kind": "hotkey", "args": {"keys": ["ctrl", "s"]}}).args["keys"] == ["ctrl", "s"]


def test_text_too_long():
    with pytest.raises(ActionError, match="dépasse"):
        validate({"kind": "type_text", "args": {"text": "a" * 2001}})


def test_empty_message_rejected():
    with pytest.raises(ActionError, match="vide"):
        validate({"kind": "send_message", "args": {"app": "WhatsApp", "contact": "Léa", "text": "  "}})


def test_describe_is_french_and_explicit_for_delete():
    a = validate({"kind": "delete_file", "args": {"path": "C:/Users/x/Documents/a.txt"}})
    assert "SUPPRIMER" in a.describe() and "Corbeille" in a.describe()


def test_non_object_rejected():
    with pytest.raises(ActionError):
        validate(["click"])
