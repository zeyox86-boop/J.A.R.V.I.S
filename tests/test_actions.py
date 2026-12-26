from actions.registry import ActionManager, ALLOWED_PROGRAMS


def test_unknown_action_rejected():
    res = ActionManager().run("rm_rf", {})
    assert not res.ok and "inconnue" in res.message


def test_sensitive_requires_confirmation():
    mgr = ActionManager()
    res = mgr.run("ouvrir_url", {"url": "https://example.com"}, confirmed=False)
    assert not res.ok and "confirmation" in res.message


def test_url_scheme_validation():
    mgr = ActionManager()
    res = mgr.run("ouvrir_url", {"url": "file:///etc/passwd"}, confirmed=True)
    assert not res.ok


def test_program_allow_list_enforced():
    mgr = ActionManager()
    res = mgr.run("lancer_programme", {"program": "powershell"}, confirmed=True)
    assert not res.ok and "non autorisé" in res.message
    assert "powershell" not in ALLOWED_PROGRAMS


def test_time_and_date_are_real():
    from datetime import datetime
    mgr = ActionManager()
    res = mgr.run("heure")
    assert res.ok and datetime.now().strftime("%H:") in res.message
    assert mgr.run("date").ok


def test_wrong_params_are_reported():
    res = ActionManager().run("heure", {"unexpected": 1})
    assert not res.ok


def test_note_creation(tmp_path, monkeypatch):
    from config import paths
    monkeypatch.setattr(paths, "get_exports_dir", lambda: tmp_path)
    res = ActionManager().run("creer_note", {"title": "Test", "content": "hello"})
    assert res.ok
    assert (tmp_path / res.data["path"].split("/")[-1]).read_text(encoding="utf-8") == "hello"


def test_actions_logged_to_memory(tmp_db):
    mgr = ActionManager(memory=tmp_db)
    mgr.run("heure")
    assert tmp_db.recent_actions(1)[0]["action"] == "heure"
