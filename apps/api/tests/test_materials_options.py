"""M43: material library (laminate / veneer / fabric / paint swatches with photos), room colours & finishes per part (new design version each time,
walls / feature / floor / curtain colours flow into the concept), whole-home assignment, and three design options per room."""
import io
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

RUN = str(int(time.time()))[-6:]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c: yield c


def hdr(c, email="admin@interioriq.com"):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"email": email, "password": "ChangeMe123!"}).json()["access_token"]}


def png(rgb, size=(64, 64)):
    b = io.BytesIO(); Image.new("RGB", size, rgb).save(b, "PNG"); return b.getvalue()


def room(c, h, pid, name, rt, L, W, door=("S", 300)):
    rid = c.post(f"/api/projects/{pid}/rooms", json={"name": name, "room_type": rt}, headers=h).json()["id"]
    for l, v in (("Length", L), ("Width", W), ("Ceiling Height", 2900)): c.put(f"/api/rooms/{rid}/measurements", json={"label": l, "value": v, "source": "USER_VERIFIED"}, headers=h)
    c.post(f"/api/rooms/{rid}/openings", json={"kind": "DOOR", "wall": door[0], "offset_mm": door[1], "width_mm": 900, "height_mm": 2100, "swing": "OUTWARD"}, headers=h).raise_for_status()
    return rid


def test_material_library(client):
    h = hdr(client)
    r = client.post("/api/materials", json={"name": "Walnut Royale", "code": f"WR{RUN}", "brand": "Merino", "kind": "laminate", "finish": "suede", "tile_mm": 1220}, headers=h)
    assert r.status_code == 201 and r.json()["kind"] == "LAMINATE" and r.json()["finish"] == "SUEDE" and not r.json()["has_photo"]
    mid = r.json()["id"]
    assert client.post("/api/materials", json={"name": "Again", "code": f"wr{RUN}", "brand": "merino"}, headers=h).status_code == 409   # same brand + code
    assert client.post("/api/materials", json={"name": "Bad", "kind": "PLASTIC"}, headers=h).status_code == 422
    assert client.post("/api/materials", json={"name": "Bad", "colour": "red"}, headers=h).status_code == 422
    up = client.post(f"/api/materials/{mid}/photo", files={"file": ("sheet.png", png((120, 80, 40)), "image/png")}, headers=h)
    col = up.json()["colour"]; rgb = [int(col[i:i + 2], 16) for i in (1, 3, 5)]
    assert up.status_code == 200 and up.json()["has_photo"] and all(abs(a - b) <= 3 for a, b in zip(rgb, (120, 80, 40)))   # colour = the photo's average (JPEG ±)
    assert client.post(f"/api/materials/{mid}/photo", files={"file": ("x.png", b"not an image", "image/png")}, headers=h).status_code == 415
    ph = client.get(f"/api/materials/{mid}/photo", headers=h); assert ph.status_code == 200 and ph.headers["content-type"] == "image/jpeg"
    lst = client.get("/api/materials", params={"q": "walnut"}, headers=h).json()
    assert any(x["id"] == mid for x in lst["materials"]) and "wardrobe" in lst["groups"]
    assert client.patch(f"/api/materials/{mid}", json={"archived": True}, headers=h).json()["archived"] is True
    assert not any(x["id"] == mid for x in client.get("/api/materials", headers=h).json()["materials"])
    client.patch(f"/api/materials/{mid}", json={"archived": False}, headers=h)


def test_room_finishes_and_whole_home(client):
    h = hdr(client)
    pid = client.post("/api/projects", json={"project_number": f"IQ-MAT-{RUN}", "name": "Laminate flat"}, headers=h).json()["id"]
    bed = room(client, h, pid, "Master bedroom", "MASTER_BEDROOM", 4250, 3600)
    kit = room(client, h, pid, "Kitchen", "KITCHEN", 3600, 3000, ("S", 2500))
    empty = room(client, h, pid, "Store", "STORE", 1500, 1200)
    assert client.get(f"/api/rooms/{bed}/materials", headers=h).status_code == 409                   # no design yet
    client.post(f"/api/projects/{pid}/concept", json={"style": "modern", "generate_missing": True}, headers=h).raise_for_status()
    r = client.get(f"/api/rooms/{bed}/materials", headers=h).json()
    groups = {g["group"] for g in r["groups"]}
    assert {"wardrobe", "bed", "walls", "floor", "feature"} <= groups and "kitchen_base" not in groups
    lam = client.post("/api/materials", json={"name": "Grey Oak", "code": f"GO{RUN}", "brand": "Century", "kind": "LAMINATE", "colour": "#8c8478", "tile_mm": 1220}, headers=h).json()
    v0 = r["version"]
    s = client.put(f"/api/rooms/{bed}/materials", json={"materials": {"wardrobe": {"material_id": lam["id"]}, "walls": {"colour": "#E8E0D0"}}}, headers=h)
    assert s.status_code == 200 and s.json()["saved_version"] == v0 + 1
    assert s.json()["materials"]["wardrobe"]["material_id"] == lam["id"] and s.json()["materials"]["walls"]["colour"] == "#e8e0d0"
    row = next(x for x in s.json()["schedule"] if x["group"] == "wardrobe"); assert row["material"] == "Grey Oak" and row["code"] == f"GO{RUN}"
    latest = client.get(f"/api/rooms/{bed}/designs/latest", headers=h).json()
    assert latest["finishes"]["walls"]["colour"] == "#e8e0d0" and latest["materials"]["wardrobe"]["material_id"] == lam["id"]   # concept follows
    for bad in ({"wardrobe": {"material_id": "nope"}}, {"roof": {"colour": "#ffffff"}}, {"walls": {"colour": "blue"}}, {"walls": {"pattern": "x"}}):
        assert client.put(f"/api/rooms/{bed}/materials", json={"materials": bad}, headers=h).status_code == 422
    # the 3D editor saving the design keeps the finishes
    obj = latest["objects"]
    client.post(f"/api/rooms/{bed}/designs", json={"objects": obj}, headers=h).raise_for_status()
    assert client.get(f"/api/rooms/{bed}/designs/latest", headers=h).json()["materials"]["wardrobe"]["material_id"] == lam["id"]
    # clearing one group
    assert "walls" not in client.put(f"/api/rooms/{bed}/materials", json={"materials": {"walls": None}}, headers=h).json()["materials"]
    # whole home: the kitchen gets the base shutter, the bedroom ignores it; a room without a design is skipped
    w = client.put(f"/api/projects/{pid}/materials", json={"materials": {"kitchen_base": {"colour": "#2f4f6f"}, "floor": {"colour": "#c9b48e"}}}, headers=h).json()
    assert set(w["rooms"]) >= {"Kitchen", "Master bedroom"}
    km = client.get(f"/api/rooms/{kit}/materials", headers=h).json()["materials"]
    assert km["kitchen_base"]["colour"] == "#2f4f6f" and "kitchen_base" not in client.get(f"/api/rooms/{bed}/materials", headers=h).json()["materials"]
    # drawings + presentation print the laminate
    from app.services import drawingset
    import pypdfium2 as pdfium
    pdf = client.get(f"/api/projects/{pid}/drawing-set.pdf", params={"room_id": bed}, headers=h).content
    t = "\n".join(p.get_textpage().get_text_range() for p in pdfium.PdfDocument(pdf))
    assert "Grey Oak" in t and f"GO{RUN}" in t
    pres = client.get(f"/api/projects/{pid}/presentation.pdf", headers=h).content
    assert "Grey Oak" in "\n".join(p.get_textpage().get_text_range() for p in pdfium.PdfDocument(pres))
    assert drawingset is not None and empty


def test_design_options(client):
    h = hdr(client)
    pid = client.post("/api/projects", json={"project_number": f"IQ-OPT-{RUN}", "name": "Options flat"}, headers=h).json()["id"]
    bed = room(client, h, pid, "Bedroom", "MASTER_BEDROOM", 4500, 4000)
    r = client.post(f"/api/rooms/{bed}/design-options", json={}, headers=h)
    assert r.status_code == 200, r.text
    opts = r.json()["options"]
    assert len(opts) == 3 and len({o["style"] for o in opts}) == 3 and [o["tier"] for o in opts] == ["BALANCED", "PREMIUM", "BUDGET"]
    assert all(o["validation"]["valid"] and o["finishes"]["style"] == o["style"] and "wardrobe" in o["materials"] for o in opts)
    beds = [next(x for x in o["objects"] if x["category"] == "Bed") for o in opts]
    assert len({(round(b["x"]), round(b["y"])) for b in beds}) >= 2                                   # at least two different layouts
    assert opts[1]["layout"] == "Bed on another wall"
    # pick option B → a saved version carrying its objects, concept and colours
    b = opts[1]
    s = client.post(f"/api/rooms/{bed}/designs", json={"objects": b["objects"], "finishes": b["finishes"], "materials": b["materials"]}, headers=h)
    assert s.status_code == 201 and s.json()["is_valid"]
    lat = client.get(f"/api/rooms/{bed}/designs/latest", headers=h).json()
    assert lat["finishes"]["style"] == b["style"] and lat["materials"]["wardrobe"] == b["materials"]["wardrobe"]
    # chosen styles; unknown style refused; kitchens vary by shape
    r = client.post(f"/api/rooms/{bed}/design-options", json={"styles": ["boho", "traditional"]}, headers=h).json()
    assert [o["style"] for o in r["options"]][:2] == ["boho", "traditional"]
    assert client.post(f"/api/rooms/{bed}/design-options", json={"styles": ["gothic"]}, headers=h).status_code == 422
    kit = room(client, h, pid, "Kitchen", "KITCHEN", 3600, 3000, ("S", 2500))
    k = client.post(f"/api/rooms/{kit}/design-options", json={}, headers=h).json()["options"]
    assert len(k) >= 2 and len({o["layout"] for o in k}) >= 2 and all("kitchen_base" in o["materials"] for o in k)
    # roles: a site engineer can't generate options
    assert client.post(f"/api/rooms/{bed}/design-options", json={}, headers=hdr(client, "amit@interioriq.com")).status_code in (401, 403)
