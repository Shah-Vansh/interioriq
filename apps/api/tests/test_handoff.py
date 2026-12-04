"""M46 whole-home hand-off: one CAD pack zip (every designed room's DXFs + home plan + working drawings + index) and HD renders queued
for every designed room at once, skipping what is already rendered for the latest version."""
import io
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import hdrender

RUN = str(int(time.time()))[-6:]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c: yield c


def hdr(c, email="admin@interioriq.com"):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"email": email, "password": "ChangeMe123!"}).json()["access_token"]}


@pytest.fixture(scope="module")
def home(client):
    h = hdr(client)
    pid = client.post("/api/projects", json={"project_number": f"HO-{RUN}", "name": "Hand-off home"}, headers=h).json()["id"]
    rooms = {}
    for name, kind, L, W in (("Master Bedroom", "BEDROOM", 4200, 3600), ("Living", "LIVING", 5200, 4200), ("Store", "STORE", 2000, 1800)):
        rid = client.post(f"/api/projects/{pid}/rooms", json={"name": name, "room_type": kind}, headers=h).json()["id"]; rooms[name] = rid
        for lab, v in (("Length", L), ("Width", W), ("Ceiling Height", 3000)):
            client.put(f"/api/rooms/{rid}/measurements", json={"label": lab, "value": v, "source": "USER_VERIFIED"}, headers=h).raise_for_status()
        if name != "Store":
            client.post(f"/api/rooms/{rid}/openings", json={"kind": "DOOR", "wall": "S", "offset_mm": 300, "width_mm": 900, "height_mm": 2100,
                                                            "swing": "INWARD_LEFT"}, headers=h).raise_for_status()
    # the store gets no design: it must be listed as left out, not break the pack
    for name in ("Master Bedroom", "Living"):
        g = client.post(f"/api/rooms/{rooms[name]}/designs/generate", json={"catalogue_filter_in_stock": False}, headers=h)
        assert g.status_code == 200, g.text
        s = client.post(f"/api/rooms/{rooms[name]}/designs", json={"objects": g.json()["objects"]}, headers=h)
        assert s.status_code in (200, 201), s.text
    return pid, rooms


def test_cad_pack_has_every_designed_room(client, home):
    pid, rooms = home; h = hdr(client)
    r = client.get(f"/api/projects/{pid}/cad-pack.zip", headers=h)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip" and f"cad-pack-HO-{RUN}.zip" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content)); names = z.namelist()
    for folder in ("Master_Bedroom", "Living"):
        dx = [n for n in names if n.startswith(folder + "/") and n.endswith(".dxf")]
        assert len(dx) == 7, (folder, dx)                                        # plan, ceiling, electrical, 4 elevations
        assert all(z.read(n)[:40].strip() for n in dx)
        assert any("-elevation-west-" in n for n in dx)
    assert "working-drawings.pdf" in names and z.read("working-drawings.pdf")[:4] == b"%PDF"
    idx = z.read("INDEX.txt").decode()
    assert "Store: no saved design" in idx and "home-plan.dxf" in idx           # not placed yet → explained
    assert not any(n.startswith("Store/") for n in names)
    # once the rooms are placed the whole-home plan joins the pack
    client.post(f"/api/projects/{pid}/home-plan/auto", headers=h).raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/projects/{pid}/cad-pack.zip", headers=h).content))
    assert "home-plan.dxf" in z.namelist()
    assert client.get(f"/api/projects/{pid}/cad-pack.zip?units=yards", headers=h).status_code == 422


def test_cad_pack_needs_a_design_and_a_staff_login(client):
    h = hdr(client)
    pid = client.post("/api/projects", json={"project_number": f"HO0-{RUN}", "name": "Empty home"}, headers=h).json()["id"]
    assert client.get(f"/api/projects/{pid}/cad-pack.zip", headers=h).status_code == 409
    assert client.get("/api/projects/nope/cad-pack.zip", headers=h).status_code == 404
    assert client.get(f"/api/projects/{pid}/cad-pack.zip").status_code in (401, 403)


@pytest.mark.skipif(not hdrender.blender(), reason="queuing HD renders needs Blender in tools/")
def test_render_all_queues_each_designed_room_once(client, home):
    pid, rooms = home; h = hdr(client)
    r = client.post(f"/api/projects/{pid}/hd-render-all", json={"views": ["front", "corner"]}, headers=h)
    assert r.status_code == 201, r.text
    out = r.json()
    assert sorted((q["room"], q["view"]) for q in out["queued"]) == [("Living", "corner"), ("Living", "front"),
                                                                     ("Master Bedroom", "corner"), ("Master Bedroom", "front")]
    assert {"room": "Store", "reason": "no saved design"} in out["skipped"]
    again = client.post(f"/api/projects/{pid}/hd-render-all", json={"views": ["front"]}, headers=h).json()
    assert again["queued"] == [] and sum(1 for s in again["skipped"] if "already queued" in s["reason"]) == 2
    forced = client.post(f"/api/projects/{pid}/hd-render-all", json={"views": ["front"], "again": True}, headers=h).json()
    assert len(forced["queued"]) == 2
    assert client.post(f"/api/projects/{pid}/hd-render-all", json={"views": ["top"]}, headers=h).status_code == 422
    assert client.post(f"/api/projects/{pid}/hd-render-all", json={"views": ["front", "front"]}, headers=h).status_code == 422
    assert client.post(f"/api/projects/{pid}/hd-render-all", json={"quality": "ultra"}, headers=h).status_code == 422
    # sales staff may look but not queue
    assert client.post(f"/api/projects/{pid}/hd-render-all", json={}, headers=hdr(client, "amit@interioriq.com")).status_code == 403
    for j in client.get(f"/api/projects/{pid}/hd-renders", headers=h).json():        # leave nothing queued for other tests
        if j["status"] == "QUEUED": client.post(f"/api/render-jobs/{j['id']}/cancel", headers=h)


def test_cad_pack_includes_the_inner_walls_of_an_L_room(client):
    h = hdr(client)
    pid = client.post("/api/projects", json={"project_number": f"HOL-{RUN}", "name": "L home"}, headers=h).json()["id"]
    rid = client.post(f"/api/projects/{pid}/rooms", json={"name": "L Living", "room_type": "LIVING"}, headers=h).json()["id"]
    for lab, v in (("Length", 5400), ("Width", 4200), ("Ceiling Height", 3000)):
        client.put(f"/api/rooms/{rid}/measurements", json={"label": lab, "value": v, "source": "USER_VERIFIED"}, headers=h).raise_for_status()
    assert client.put(f"/api/rooms/{rid}/shape", json={"shape": {"type": "CUTS", "cuts": {"NE": [1800, 1500]}}}, headers=h).status_code == 200
    g = client.post(f"/api/rooms/{rid}/designs/generate", json={"catalogue_filter_in_stock": False}, headers=h).json()
    client.post(f"/api/rooms/{rid}/designs", json={"objects": g["objects"]}, headers=h).raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/projects/{pid}/cad-pack.zip", headers=h).content)); names = z.namelist()
    assert any("-elevation-north_2-" in n for n in names) and any("-elevation-east_2-" in n for n in names), names
    assert client.get(f"/api/rooms/{rid}/drawings/elevation/dxf?wall=NORTH_2", headers=h).status_code == 200
