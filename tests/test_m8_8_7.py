"""M8 8.7: search everywhere (memory, M4 repo knowledge, M6 Cloudroom storage on laptop only) and two-way sync
(layers, facts, lessons, clashes where laptop wins with history kept, deletes on one side, offline then online)."""
from __future__ import annotations

import json
import time
from types import SimpleNamespace

import httpx

from prometheus import backup, cloudroom_storage, projects, sync
from prometheus.memory.corrections import add as add_lesson, all_lessons, remove as remove_lesson
from prometheus.memory.facts import Facts
from prometheus.memory.store import Store


def _cloudroom_setup(tmp_path, store):
    recovery_code = "AAAAA-BBBBB-CCCCC-DDDDD-EEEEE-FFFFF"
    salt = b"s" * 16
    key = backup.derive_key(recovery_code, salt)
    st = cloudroom_storage.Storage(store, tmp_path / "outbox", key=lambda: (salt, key))
    return st, recovery_code


def test_search_everywhere_finds_memory_repo_and_cloudroom_laptop_only(tmp_path):
    from prometheus.memory import search
    from prometheus.repos import knowledge

    s = Store(tmp_path / "m.db")
    projects.ready(s)
    s.add_memory("Use solar inverters for shed backup", source="chat: Home")
    s.add_document("repo:owner/notes-repo:0", "Grid Architecture", "from owner/notes-repo at abc1234",
                   "Inverter sizing rules for battery bank capacity.", private=True)
    cr_store, code = _cloudroom_setup(tmp_path, s)
    payload = json.dumps({"notes": [{"key": "repo:cloud/docs:0", "title": "Cloudrun Note",
                                     "source": "from cloud/docs at def5678",
                                     "text": "Remote inverter failover procedure."}]}).encode("utf-8")
    cr_store.queue("knowledge", cloudroom_storage.KNOWLEDGE, payload)

    laptop_cfg = SimpleNamespace(role="laptop", cloudroom_storage=True)
    hits = search.search_everywhere(s, "inverter", settings=laptop_cfg, storage=cr_store, limit=10)
    origins = {h["origin"] for h in hits}
    assert {"memory", "repo", "cloudroom"} <= origins
    assert all(h["where"] for h in hits)

    cloud_cfg = SimpleNamespace(role="cloud", cloudroom_storage=True)
    cloud_hits = search.search_everywhere(s, "failover", settings=cloud_cfg, storage=cr_store, limit=10)
    assert not any(h["origin"] == "cloudroom" for h in cloud_hits)


def test_sync_layers_facts_and_lessons_and_laptop_wins_on_clash(tmp_path):
    from prometheus.safety.paths import PathPolicy

    laptop = Store(tmp_path / "laptop.db")
    cloud = Store(tmp_path / "cloud.db")
    for s in (laptop, cloud):
        projects.ready(s)

    home_l = tmp_path / "h_l"
    (home_l / "Documents").mkdir(parents=True)
    pol_l = PathPolicy(home=home_l, data_dir=tmp_path / "d_l", code_dir=tmp_path / "c_l")
    pid_l = projects.create(laptop, pol_l, home_l, "Alpha", about="alpha rules")
    laptop.add_memory("Alpha deployment runs on Fridays", source="chat", project_id=pid_l)
    lf = Facts(laptop)
    lf.save("me", "city", "Pune", source="you said")
    add_lesson(laptop, "preference", "I prefer concise changelogs", project_id=pid_l, source="chat: Alpha")

    # initial sync laptop -> cloud
    sync.merge(cloud, sync.export(laptop, 0), prefer_incoming=True)
    cf = Facts(cloud)
    assert [(m.text, m.project_id) for m in cloud.memories()] == [("Alpha deployment runs on Fridays", 1)]
    assert [(f.subject, f.attribute, f.value, f.kind) for f in cf.current()] == [("me", "city", "Pune", "stated")]
    assert [l["text"] for l in all_lessons(cloud)] == ["I prefer concise changelogs"]

    # Both sides diverge offline: cloud changes city -> Mumbai, laptop changes city -> Delhi
    cf.change(cf.current()[0].id, "Mumbai", source="cloud chat")
    lf.change(lf.current()[0].id, "Delhi", source="laptop chat")

    # Laptop pulls from cloud (`prefer_incoming=False` => laptop wins; Mumbai kept in history)
    sync.merge(laptop, sync.export(cloud, 0), prefer_incoming=False, trust_goals=False)
    # Cloud pulls from laptop (`prefer_incoming=True` => incoming laptop wins; Mumbai kept in history)
    sync.merge(cloud, sync.export(laptop, 0), prefer_incoming=True)

    for s, fobj in ((laptop, lf), (cloud, cf)):
        current_cities = [x.value for x in fobj.about("me", past=False) if x.attribute == "city"]
        past_cities = [x.value for x in fobj.about("me", past=True) if x.until is not None and x.attribute == "city"]
        assert current_cities == ["Delhi"], current_cities
        assert "Mumbai" in past_cities and "Pune" in past_cities, past_cities


def test_sync_deletes_on_one_side_and_offline_then_online(tmp_path, monkeypatch):
    from prometheus import config

    laptop = Store(tmp_path / "laptop.db")
    cloud = Store(tmp_path / "cloud.db")
    for s in (laptop, cloud):
        projects.ready(s)
    lf = Facts(laptop)
    fid, _ = lf.save("me", "coffee", "filter", source="you said")
    mid = laptop.add_memory("Meet Sam at 5pm", source="chat")
    lid = add_lesson(laptop, "task", "Put dates in ISO format", source="chat")

    sync.merge(cloud, sync.export(laptop, 0), prefer_incoming=True)
    cf = Facts(cloud)
    assert len(cloud.memories()) == 1 and len(cf.current()) == 1 and len(all_lessons(cloud)) == 1

    # Delete on cloud while offline; delete lesson on laptop
    cloud.delete_memory(cloud.memories()[0].id)
    cf.remove(cf.current()[0].id)
    remove_lesson(laptop, lid)

    # First sync fails offline (TransportError): status records offline and preserves pending state
    monkeypatch.setattr(sync, "token", lambda create=False: "sync-secret-token")
    svc = SimpleNamespace(
        settings=SimpleNamespace(cloud_url="http://cloud.local", role="laptop"),
        store=laptop,
        approvals=None,
    )

    def offline_handler(req):
        raise httpx.ConnectError("offline")

    clock = sync.SyncClock(svc, http=httpx.Client(transport=httpx.MockTransport(offline_handler)))
    assert "Couldn't reach" in clock.once()

    # Now back online: exchange through real sync.export/merge handler
    def online_handler(req):
        body = json.loads(req.content)
        got = sync.merge(cloud, body["data"], prefer_incoming=True)
        back = sync.export(cloud, float(body.get("since") or 0))
        return httpx.Response(200, json={"data": back, "got": got})

    clock.http = httpx.Client(transport=httpx.MockTransport(online_handler))
    res = clock.once()
    assert "Synced" in res
    assert laptop.memories() == [] and cloud.memories() == []
    assert lf.current() == [] and cf.current() == []
    assert all_lessons(laptop) == [] and all_lessons(cloud) == []
