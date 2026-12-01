"""M45 real 3D models for catalogue items: a .glb or a zipped .gltf/.obj/... is checked by content, unpacked safely, converted by Blender to
one normalised GLB (origin at the footprint centre on the floor, size measured), served to staff only, turned, removed; the HD-render spec uses
the item's own model, else a free default chosen by the room's STYLE (a chesterfield only in a luxury room)."""
import io
import os
import struct
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import hdrender, models3d

RUN = str(int(time.time()))[-6:]
OBJ = "v 0 0 0\nv 2 0 0\nv 2 1 0\nv 0 1 0\nv 0 0 0.5\nv 2 0 0.5\nv 2 1 0.5\nv 0 1 0.5\nf 1 2 3 4\nf 5 6 7 8\nf 1 2 6 5\nf 2 3 7 6\nf 3 4 8 7\nf 4 1 5 8\n"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c: yield c


def hdr(c, email="admin@interioriq.com"):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"email": email, "password": "ChangeMe123!"}).json()["access_token"]}


def zipped(files: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in files.items(): z.writestr(n, d)
    return b.getvalue()


def tiny_glb() -> bytes:
    js = b'{"asset":{"version":"2.0"},"scenes":[{"nodes":[]}],"scene":0}'; js += b" " * (-len(js) % 4)
    return b"glTF" + struct.pack("<II", 2, 12 + 8 + len(js)) + struct.pack("<I", len(js)) + b"JSON" + js


@pytest.fixture(scope="module")
def item(client):
    h = hdr(client)
    r = client.post("/api/catalogue/items", json={"sku": f"SOFA-M-{RUN}", "name": "Test sofa", "kind": "FURNITURE", "category": "Sofa", "unit": "No.",
                                                   "price": "45000", "length_mm": 2100, "width_mm": 900, "height_mm": 800}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_rejects_bad_files(client, item):
    h = hdr(client)
    up = lambda name, data: client.post(f"/api/catalogue/items/{item['id']}/model", files={"file": (name, data, "application/octet-stream")}, headers=h)
    assert up("x.glb", b"not a model").status_code == 415
    assert up("x.zip", zipped({"../evil.obj": OBJ})).status_code == 422
    assert up("x.zip", zipped({"readme.txt": "hello"})).status_code == 422
    assert up("x.glb", b"").status_code == 422
    assert client.post(f"/api/catalogue/items/{item['id']}/model", files={"file": ("x.glb", tiny_glb(), "model/gltf-binary")}, headers=hdr(client, "amit@interioriq.com")).status_code in (401, 403)


@pytest.mark.skipif(not hdrender.blender(), reason="converting needs Blender in tools/")
def test_zip_obj_is_converted_and_served(client, item):
    h = hdr(client)
    r = client.post(f"/api/catalogue/items/{item['id']}/model", files={"file": ("sofa.zip", zipped({"model/sofa.obj": OBJ}), "application/zip")}, headers=h)
    assert r.status_code == 200, r.text
    it = r.json(); assert it["has_model"] and it["model_turn"] == 0 and it["model_v"]
    from app.core.database import SessionLocal
    from app.models import models as m
    db = SessionLocal()
    try: row = db.get(m.FurnitureItem, item["id"]); dims = [float(x) for x in row.model_dims.split()]
    finally: db.close()
    assert sorted(round(x, 2) for x in dims) == [0.5, 1.0, 2.0]                          # measured in metres
    g = client.get(f"/api/catalogue/items/{item['id']}/model", headers=h); assert g.status_code == 200 and g.content[:4] == b"glTF"
    # designers may maintain models; turning; the furniture list tells the 3D views
    d = hdr(client, "kiran@interioriq.com")
    assert client.post(f"/api/catalogue/items/{item['id']}/model/turn", json={"turn": 90}, headers=d).json()["model_turn"] == 90
    assert client.post(f"/api/catalogue/items/{item['id']}/model/turn", json={"turn": 45}, headers=d).status_code == 422
    f = next(x for x in client.get("/api/catalogue/furniture", headers=h).json() if x["sku"] == item["sku"])
    assert f["has_model"] and f["model_turn"] == 90 and f["id"] == item["id"]
    # the HD render spec uses the item's own model
    from app.core.database import SessionLocal
    db = SessionLocal()
    try: ref = hdrender.model_for(db, {"sku": item["sku"], "category": "Sofa"}, {}, style="modern")
    finally: db.close()
    assert ref["own"] and ref["glb"].endswith(".glb") and ref["turn"] == 90
    r = client.delete(f"/api/catalogue/items/{item['id']}/model", headers=h); assert not r.json()["has_model"]
    assert client.get(f"/api/catalogue/items/{item['id']}/model", headers=h).status_code == 404


def test_defaults_follow_the_room_style(client):
    mf = {"glb": {"sofa_03": {"glb": "glb/sofa_03.glb"}, "modern_arm_chair_01": {"glb": "glb/a.glb"}, "coffee_table_round_01": {"glb": "glb/c.glb"},
                  "sofa_02": {"glb": "glb/s2.glb"}, "CoffeeTable_01": {"glb": "glb/ct.glb"}, "ArmChair_01": {"glb": "glb/ac.glb"}}}
    from app.core.database import SessionLocal
    db = SessionLocal()
    try:
        pick = lambda cat, style: (hdrender.model_for(db, {"category": cat}, mf, style=style) or {}).get("id")
        assert pick("Sofa", "modern") is None and pick("Sofa", "luxury") == "sofa_03" and pick("Sofa", "traditional") == "sofa_02"
        assert pick("Armchair", "modern") == "modern_arm_chair_01" and pick("Coffee Table", "traditional") == "CoffeeTable_01"
        assert pick("Bed", "luxury") is None and pick("Coffee Table", None) == "coffee_table_round_01"
        assert hdrender.model_for(db, {"category": "Sofa"}, mf, use_defaults=False, style="luxury") is None
    finally: db.close()
    h = hdr(client); d = client.get("/api/render-assets/defaults", headers=h)
    assert d.status_code == 200 and isinstance(d.json(), dict)
    assert client.get("/api/render-assets/glb/..%2Fmanifest", headers=h).status_code == 404
