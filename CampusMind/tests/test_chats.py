from backend import config, rag, store


def test_chats_are_private_to_each_browser(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SQLITE_PATH", str(tmp_path / "t.db"))
    store.init()
    store.save_chat("browser_aaaa", "c1", "First", [{"role": "user", "content": "hi"}])
    assert [c["title"] for c in store.list_chats("browser_aaaa")] == ["First"]
    assert store.list_chats("browser_bbbb") == []
    assert store.get_chat("browser_bbbb", "c1") is None
    store.delete_chat("browser_aaaa", "c1")
    assert store.list_chats("browser_aaaa") == []


def test_citation_check():
    assert rag.check_citations("Needs 75% [1].", 2) is None
    assert rag.check_citations("Needs 75%.", 2) == "missing"
    assert rag.check_citations("Needs 75% [5].", 2) == "invalid"
    assert rag.check_citations(config.NOT_FOUND, 0) is None
