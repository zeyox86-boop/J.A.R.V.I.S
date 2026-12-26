def test_conversation_and_messages(tmp_db):
    conv = tmp_db.create_conversation("Test")
    tmp_db.add_message(conv, "user", "Bonjour")
    tmp_db.add_message(conv, "assistant", "Bonjour Monsieur", routed_via="groq/llama")
    msgs = tmp_db.get_messages(conv)
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[1]["routed_via"] == "groq/llama"


def test_limit_returns_latest_in_order(tmp_db):
    conv = tmp_db.create_conversation()
    for i in range(10):
        tmp_db.add_message(conv, "user", f"m{i}")
    last = tmp_db.get_messages(conv, limit=3)
    assert [m["content"] for m in last] == ["m7", "m8", "m9"]


def test_invalid_role_rejected(tmp_db):
    from core.exceptions import MemoryError as MemErr
    import pytest
    conv = tmp_db.create_conversation()
    with pytest.raises(MemErr):
        tmp_db.add_message(conv, "hacker", "x")


def test_delete_cascades(tmp_db):
    conv = tmp_db.create_conversation()
    tmp_db.add_message(conv, "user", "x")
    tmp_db.delete_conversation(conv)
    assert tmp_db.get_messages(conv) == []


def test_facts(tmp_db):
    tmp_db.remember("nom", "Tony")
    tmp_db.remember("nom", "Tony Stark")
    assert tmp_db.recall("nom") == "Tony Stark"
    assert tmp_db.forget("nom") is True
    assert tmp_db.recall("nom") is None


def test_action_log_and_stats(tmp_db):
    tmp_db.log_action("heure", "[]", True, "Il est 10:00.")
    assert tmp_db.recent_actions(1)[0]["action"] == "heure"
    stats = tmp_db.stats()
    assert stats["actions"] == 1
    assert stats["db_size_bytes"] > 0


def test_search(tmp_db):
    conv = tmp_db.create_conversation()
    tmp_db.add_message(conv, "user", "météo de Paris")
    assert len(tmp_db.search_messages("Paris")) == 1
