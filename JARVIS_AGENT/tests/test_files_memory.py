import pytest

from jarvis_agent import files
from jarvis_agent.memory import AgentMemory
from jarvis_agent.security import PolicyError


@pytest.fixture
def roots(tmp_path):
    docs = tmp_path / "Documents"
    docs.mkdir()
    return [str(docs)], docs


def test_create_folder_is_real(roots):
    root_list, docs = roots
    ok, _ = files.create_folder(str(docs / "Projets" / "2026"), root_list)
    assert ok and (docs / "Projets" / "2026").is_dir()


def test_move_and_verify(roots):
    root_list, docs = roots
    src = docs / "note.txt"
    src.write_text("bonjour", encoding="utf-8")
    ok, detail = files.move(str(src), str(docs / "archive" / "note.txt"), root_list)
    assert ok, detail
    assert not src.exists() and (docs / "archive" / "note.txt").read_text(encoding="utf-8") == "bonjour"


def test_move_refuses_overwrite(roots):
    root_list, docs = roots
    (docs / "a.txt").write_text("1")
    (docs / "b.txt").write_text("2")
    ok, detail = files.move(str(docs / "a.txt"), str(docs / "b.txt"), root_list)
    assert not ok and "existe déjà" in detail
    assert (docs / "a.txt").exists()


def test_rename_and_verify(roots):
    root_list, docs = roots
    (docs / "old.docx").write_text("x")
    ok, _ = files.rename(str(docs / "old.docx"), "nouveau.docx", root_list)
    assert ok and (docs / "nouveau.docx").exists() and not (docs / "old.docx").exists()


def test_rename_rejects_separators(roots):
    root_list, docs = roots
    (docs / "a.txt").write_text("x")
    ok, detail = files.rename(str(docs / "a.txt"), "../escape.txt", root_list)
    assert not ok and "séparateur" in detail


def test_search_finds_names(roots):
    root_list, docs = roots
    (docs / "facture_2026.pdf").write_text("x")
    (docs / "sub").mkdir()
    (docs / "sub" / "FACTURE_old.pdf").write_text("x")
    ok, detail = files.search("facture", root_list)
    assert ok and "2 résultat" in detail


def test_outside_root_refused(roots, tmp_path):
    root_list, _docs = roots
    outside = tmp_path / "secret.txt"
    outside.write_text("x")
    with pytest.raises(PolicyError):
        files.move(str(outside), str(_docs / "x.txt"), root_list)


def test_delete_goes_through_recycle_bin(roots, monkeypatch):
    root_list, docs = roots
    target = docs / "vieux.txt"
    target.write_text("x")
    calls = []

    def fake_send2trash(path):
        # send2trash is the real Recycle Bin mechanism; here we record the call and move the file.
        calls.append(path)
        import os
        os.remove(path)

    import sys
    import types
    monkeypatch.setitem(sys.modules, "send2trash", types.SimpleNamespace(send2trash=fake_send2trash))
    ok, _ = files.delete_to_recycle_bin(str(target), root_list)
    assert ok and calls == [str(target.resolve())]


def test_delete_refused_without_send2trash(roots, monkeypatch):
    root_list, docs = roots
    target = docs / "keep.txt"
    target.write_text("x")
    import sys
    monkeypatch.setitem(sys.modules, "send2trash", None)  # import will fail
    ok, detail = files.delete_to_recycle_bin(str(target), root_list)
    assert not ok and target.exists() and "Rien n'a été supprimé" in detail


def test_memory_round_trip(tmp_path):
    mem = AgentMemory(tmp_path / "m.db")
    run = mem.start_run("crée le dossier Projets")
    mem.log_step(run, 1, "create_folder", {"path": "x"}, "vérifié", "Dossier créé")
    mem.finish_run(run, "réussi", "Dossier Projets créé")
    assert mem.recent_context(5) == ["Instruction « crée le dossier Projets » — réussi — Dossier Projets créé"]
    steps = mem.run_steps(run)
    assert steps[0]["status"] == "vérifié" and steps[0]["args"] == {"path": "x"}
    mem.close()
