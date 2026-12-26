import pytest

from jarvis_agent.actions import validate
from jarvis_agent.security import (PolicyError, check_app, check_hotkey, check_path,
                                   check_web_url, check_window_title, needs_confirmation)


def act(kind, **args):
    return validate({"kind": kind, "args": args})


def test_path_inside_allowed_root(tmp_path):
    root = tmp_path / "Documents"
    root.mkdir()
    assert check_path(str(root / "a.txt"), [str(root)]) == (root / "a.txt").resolve()


def test_path_outside_root_refused(tmp_path):
    root = tmp_path / "Documents"
    root.mkdir()
    with pytest.raises(PolicyError, match="hors des dossiers"):
        check_path(str(tmp_path / "other.txt"), [str(root)])


def test_path_traversal_refused(tmp_path):
    root = tmp_path / "Documents"
    root.mkdir()
    with pytest.raises(PolicyError):
        check_path(str(root / ".." / "secret.txt"), [str(root)])


def test_no_roots_refuses_everything(tmp_path):
    with pytest.raises(PolicyError, match="Aucun dossier"):
        check_path(str(tmp_path), [])


def test_password_window_blocks_typing():
    with pytest.raises(PolicyError, match="sensible"):
        check_window_title("Bitwarden - Coffre", act("type_text", text="x"))


def test_terminal_blocks_typing_but_not_clicks():
    with pytest.raises(PolicyError, match="Terminal"):
        check_window_title("Windows PowerShell", act("type_text", text="dir"))
    check_window_title("Windows PowerShell", act("click", x=1, y=1))  # click tolerated


def test_normal_window_allows_typing():
    check_window_title("Sans titre - Bloc-notes", act("type_text", text="bonjour"))


@pytest.mark.parametrize("name", ["cmd", "powershell", "regedit.exe", "taskmgr", "Terminal"])
def test_denied_apps(name):
    with pytest.raises(PolicyError):
        check_app(name)


def test_allowed_apps():
    check_app("Discord")
    check_app("WhatsApp")
    check_app("Chrome")


@pytest.mark.parametrize("keys", [["win", "r"], ["Windows", "R"], ["ctrl", "alt", "delete"],
                                  ["ctrl", "shift", "esc"], ["win", "l"]])
def test_denied_hotkeys(keys):
    with pytest.raises(PolicyError):
        check_hotkey(keys)


def test_allowed_hotkey():
    check_hotkey(["ctrl", "s"])


def test_confirmation_policy():
    assert needs_confirmation(act("send_message", app="WhatsApp", contact="A", text="b"))
    assert needs_confirmation(act("delete_file", path="x"))
    assert needs_confirmation(act("close_window", title="x"))
    assert needs_confirmation(act("hotkey", keys=["alt", "f4"]))
    assert not needs_confirmation(act("click", x=1, y=1))
    assert not needs_confirmation(act("type_text", text="hi"))


def test_web_allowlist():
    domains = ["google.com", "discord.com"]
    assert check_web_url("https://www.google.com/search?q=x", domains)
    assert check_web_url("https://discord.com/app", domains)
    with pytest.raises(PolicyError):
        check_web_url("https://evil.example.com", domains)
    with pytest.raises(PolicyError):
        check_web_url("file:///C:/Windows/system.ini", domains)
    with pytest.raises(PolicyError):
        check_web_url("https://google.com.evil.net", domains)
