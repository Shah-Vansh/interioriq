"""M44 HD renders: the Blender scene spec is built from the SAVED design (metres, back walls, laminates per part, concept, downlights),
the camera is framed like an interior photographer's (opposite wall, eye height, level, wide lens, not inside furniture), render jobs queue /
cancel / run → a RENDER document. A real Blender render runs only with IQ_TEST_BLENDER=1 (it takes a minute)."""
import io
import os
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.models import models as m
from app.services import hdrender

RUN = str(int(time.time()))[-6:]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c: yield c


def hdr(c, email="admin@interioriq.com"):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"email": email, "password": "ChangeMe123!"}).json()["access_token"]}


@pytest.fixture(scope="module")
def bedroom(client):
    h = hdr(client)
    pid = client.post("/api/projects", json={"project_number": f"IQ-HD-{RUN}", "name": "HD flat"}, headers=h).json()["id"]
    rid = client.post(f"/api/projects/{pid}/rooms", json={"name": "Master bedroom", "room_type": "MASTER_BEDROOM"}, headers=h).json()["id"]
    for l, v in (("Length", 4500), ("Width", 4000), ("Ceiling Height", 2900)): client.put(f"/api/rooms/{rid}/measurements", json={"label": l, "value": v, "source": "USER_VERIFIED"}, headers=h)
    client.post(f"/api/rooms/{rid}/openings", json={"kind": "DOOR", "wall": "S", "offset_mm": 300, "width_mm": 900, "height_mm": 2100, "swing": "OUTWARD"}, headers=h).raise_for_status()
    client.post(f"/api/rooms/{rid}/openings", json={"kind": "WINDOW", "wall": "E", "offset_mm": 1200, "width_mm": 1500, "height_mm": 1200, "sill_mm": 900}, headers=h).raise_for_status()
    client.post(f"/api/projects/{pid}/concept", json={"style": "modern", "generate_missing": True}, headers=h).raise_for_status()
    lam = client.post("/api/materials", json={"name": "Grey Suede", "code": f"GS{RUN}", "kind": "LAMINATE", "finish": "SUEDE", "tile_mm": 1220}, headers=h).json()
    b = io.BytesIO(); Image.new("RGB", (64, 128), (120, 120, 118)).save(b, "PNG")
    client.post(f"/api/materials/{lam['id']}/photo", files={"file": ("g.png", b.getvalue(), "image/png")}, headers=h).raise_for_status()
    client.put(f"/api/rooms/{rid}/materials", json={"materials": {"wardrobe": {"material_id": lam["id"]}, "bed": {"colour": "#4a5a52"}}}, headers=h).raise_for_status()
    return pid, rid


def test_spec_from_the_saved_design(client, bedroom):
    from app.core.database import SessionLocal
    pid, rid = bedroom; db = SessionLocal()
    try: sp = hdrender.spec(db, rid, None, "front", "draft", 11, True)
    finally: db.close()
    r = sp["room"]; assert (r["L"], r["W"], r["H"], r["type"]) == (4.5, 4.0, 2.9, "MASTER_BEDROOM") and len(r["outline"]) == 4
    bed = next(o for o in sp["objects"] if o["category"] == "Bed"); war = next(o for o in sp["objects"] if o["category"] == "Wardrobe")
    assert bed["length"] < 3 and war["skin"]["front"]["image"].endswith(".jpg") and war["skin"]["front"]["tile_m"] == 1.22 and war["skin"]["front"]["finish"] == "SUEDE"
    assert bed["skin"]["fabric"]["tint"] == "#4a5a52" and bed["skin"]["fabric"]["tex"] == "linen"
    assert war["wall"] in "NSEW" and sp["finishes"]["style"] == "modern" and sp["finishes"]["accent"]["to"] < 10              # metres, not mm
    assert sp["downlights"] and all(0 < x < 4.5 and 0 < y < 4.0 for x, y in sp["downlights"])
    assert {o["kind"] for o in sp["openings"]} == {"DOOR", "WINDOW"} and sp["quality"] == hdrender.QUALITY["draft"] and sp["light"]["day"] > 0.5
    cam = sp["camera"]; assert cam["pos"][2] == cam["target"][2] == 1.2 and 12 <= cam["lens"] <= 24                               # level: verticals stay vertical
    acc = sp["finishes"]["accent"]["wall"]; x, y = cam["pos"][:2]
    assert {"N": y < 2.0, "S": y > 2.0, "E": x < 2.25, "W": x > 2.25}[acc]                                                       # stands across from the feature wall
    for o in sp["objects"]:                                                                                                    # not inside furniture
        assert not (o["x"] - 0.05 < x < o["x"] + o["length"] + 0.05 and o["y"] - 0.05 < y < o["y"] + o["width"] + 0.05 and o["height"] > 0.9)


def test_queue_cancel_and_process(client, bedroom, monkeypatch, tmp_path):
    pid, rid = bedroom; h = hdr(client)
    st = client.get("/api/hd-render/status", headers=h).json(); assert "draft" in st["qualities"]
    monkeypatch.setattr(hdrender, "blender", lambda: "blender.exe")
    for bad in ({"view": "top"}, {"quality": "ultra"}, {"hour": 3}): assert client.post(f"/api/rooms/{rid}/hd-render", json=bad, headers=h).status_code == 422
    j = client.post(f"/api/rooms/{rid}/hd-render", json={"view": "front", "quality": "draft"}, headers=h)
    assert j.status_code == 201 and j.json()["status"] == "QUEUED"
    j2 = client.post(f"/api/rooms/{rid}/hd-render", json={"view": "corner"}, headers=h).json(); assert j2["ahead"] == 1
    assert client.post(f"/api/render-jobs/{j2['id']}/cancel", headers=h).json()["status"] == "CANCELLED"
    assert client.post(f"/api/render-jobs/{j2['id']}/cancel", headers=h).status_code == 409
    assert client.post(f"/api/rooms/{rid}/hd-render", json={}, headers=hdr(client, "amit@interioriq.com")).status_code in (401, 403)   # site engineer
    # the worker: claim → 'render' (fake Blender writes an image) → RENDER document
    def fake_run(sp, out, timeout_s=0, on_line=None):
        Image.new("RGB", (sp["quality"]["w"] // 10, sp["quality"]["h"] // 10), (200, 190, 180)).save(out); return out
    monkeypatch.setattr(hdrender, "run", fake_run)
    from app.core.database import SessionLocal
    jid = hdrender.claim_next(SessionLocal); assert jid == j.json()["id"] and hdrender.claim_next(SessionLocal) is None
    hdrender.process(SessionLocal, jid)
    rows = client.get(f"/api/rooms/{rid}/hd-renders", headers=h).json(); done = next(x for x in rows if x["id"] == jid)
    assert done["status"] == "DONE" and done["document_id"] and done["version"]
    docs = client.get(f"/api/projects/{pid}/documents", params={"category": "RENDER"}, headers=h).json()
    assert any(d["id"] == done["document_id"] and d["name"].startswith("HD render - Master bedroom") for d in docs)
    # a failing render is reported, not lost
    monkeypatch.setattr(hdrender, "run", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Blender stopped: out of memory")))
    j3 = client.post(f"/api/rooms/{rid}/hd-render", json={}, headers=h).json(); hdrender.process(SessionLocal, hdrender.claim_next(SessionLocal))
    assert next(x for x in client.get(f"/api/rooms/{rid}/hd-renders", headers=h).json() if x["id"] == j3["id"])["error"].endswith("out of memory")


@pytest.mark.skipif(os.environ.get("IQ_TEST_BLENDER") != "1" or not hdrender.blender(), reason="set IQ_TEST_BLENDER=1 to run a real Blender render (about a minute)")
def test_real_blender_render(client, bedroom, tmp_path):
    from app.core.database import SessionLocal
    pid, rid = bedroom; db = SessionLocal()
    try: sp = hdrender.spec(db, rid, None, "front", "draft", 11, True)
    finally: db.close()
    sp["quality"] = {"w": 320, "h": 180, "samples": 4}
    out = hdrender.run(sp, str(tmp_path / "r.png"))
    im = Image.open(out); assert im.size == (320, 180) and len(set(im.convert("L").getdata())) > 20       # a real picture, not a blank
