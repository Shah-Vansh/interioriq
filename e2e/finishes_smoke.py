"""Real-browser test of M43: Start here (new project, rooms with feet-inch sizes + a site photo), Design options (three designs, use one),
Colours & laminates (upload a laminate sheet to the library, put it on the wardrobe shutters with a live 3D preview, save; same colour for every
room), and the working drawings printing the laminate's name and code; M46: the CAD pack ZIP and HD photos of every room in one click."""
import os, sys, tempfile, time
import httpx
import pypdfium2 as pdfium
from PIL import Image
from playwright.sync_api import sync_playwright

API, WEB = os.environ.get("IQ_API", "http://localhost:8000/api"), os.environ.get("IQ_WEB", "http://localhost:3000")
SHOTS = os.environ.get("SHOTS", os.path.join(tempfile.gettempdir(), "iq_shots")); os.makedirs(SHOTS, exist_ok=True)
RUN = str(int(time.time()))[-6:]; PN = f"FIN-{RUN}"
c = httpx.Client(timeout=300)
H = {"Authorization": "Bearer " + c.post(f"{API}/auth/login", json={"email": "admin@interioriq.com", "password": "ChangeMe123!"}).json()["access_token"]}
tmp = tempfile.mkdtemp()
sheet = os.path.join(tmp, "walnut-sheet.png"); site = os.path.join(tmp, "site.jpg")
img = Image.new("RGB", (300, 600), (96, 64, 40))
for y in range(0, 600, 6):
    for x in range(300): img.putpixel((x, y), (120, 82, 52))
img.save(sheet); Image.new("RGB", (400, 300), (200, 200, 190)).save(site)

fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name, extra)
    if not ok: fails.append(name)

def pdf_text(b): d = pdfium.PdfDocument(b); return "\n".join(d[i].get_textpage().get_text_range() for i in range(len(d)))

with sync_playwright() as p:
    br = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    ctx = br.new_context(viewport={"width": 1500, "height": 1000}, accept_downloads=True); page = ctx.new_page(); problems = []
    page.set_default_timeout(90000); page.set_default_navigation_timeout(90000)
    page.on("pageerror", lambda e: problems.append(f"pageerror: {str(e)[:150]}"))
    page.on("response", lambda r: problems.append(f"HTTP {r.status} {r.url}") if r.status >= 400 and r.status not in (409, 422) else None)
    page.goto(f"{WEB}/login"); page.fill("#email", "admin@interioriq.com"); page.fill("#password", "ChangeMe123!"); page.click("button:has-text('Sign in')"); page.wait_for_url("**/dashboard")

    # 1 · Start here: new project + rooms in feet-inches + a photo
    page.goto(f"{WEB}/design/setup"); page.get_by_label("New project number").fill(PN); page.get_by_label("New project name").fill("Laminate residence")
    page.get_by_role("button", name="Create").click(); page.wait_for_selector("text=Project created")
    page.get_by_label("Room 1 name").fill("Master bedroom"); page.get_by_label("Room 1 type").select_option("MASTER_BEDROOM")
    page.get_by_label("Room 1 length").fill("14'0\""); page.get_by_label("Room 1 width").fill("12'6\""); page.get_by_label("Room 1 photos").set_input_files(site)
    page.get_by_role("button", name="Another room").click()
    page.get_by_label("Room 2 name").fill("Kitchen"); page.get_by_label("Room 2 type").select_option("KITCHEN")
    page.get_by_label("Room 2 length").fill("12"); page.get_by_label("Room 2 width").fill("10")
    page.get_by_role("button", name="Save rooms").click(); page.wait_for_selector("text=Rooms saved")
    chips = page.get_by_test_id("room-chips").inner_text()
    check("rooms saved with feet-inch sizes", "Master bedroom · 14'-0\" × 12'-6\"" in chips and "Kitchen · 12'-0\" × 10'-0\"" in chips, chips)
    pid = next(x["id"] for x in c.get(f"{API}/projects", headers=H).json() if x["project_number"] == PN)
    rooms = {r["name"]: r for r in c.get(f"{API}/projects/{pid}/rooms", headers=H).json()}
    docs = c.get(f"{API}/projects/{pid}/documents", params={"category": "SITE_PHOTO"}, headers=H).json()
    check("site photo stored against the room", any(d["room_id"] == rooms["Master bedroom"]["id"] for d in docs))
    for name, w, o in (("Master bedroom", "S", 300), ("Kitchen", "S", 2500)):
        c.post(f"{API}/rooms/{rooms[name]['id']}/openings", json={"kind": "DOOR", "wall": w, "offset_mm": o, "width_mm": 900, "height_mm": 2100, "swing": "OUTWARD"}, headers=H).raise_for_status()

    def pick(room):
        page.wait_for_selector(f"select[aria-label=Project] option:has-text('{PN}')", state="attached")
        page.get_by_label("Project", exact=True).select_option(label=f"{PN} · Laminate residence"); page.wait_for_timeout(800)
        page.get_by_label("Room", exact=True).select_option(label=next(o for o in page.get_by_label("Room", exact=True).locator("option").all_inner_texts() if o.startswith(room)))
        page.wait_for_timeout(800)

    # 2 · Design options: three designs, use B
    page.goto(f"{WEB}/design/options"); pick("Master bedroom")
    page.get_by_role("button", name="Show 3 design options").click(); page.get_by_test_id("design-options").wait_for(timeout=240000)
    cards = page.locator("[data-option]")
    check("three design options shown", cards.count() == 3 and len({cards.nth(i).inner_text().split("\n")[0] for i in range(3)}) == 3)
    page.screenshot(path=f"{SHOTS}/options.png", full_page=True)
    page.get_by_role("button", name="Use option B").click(); page.wait_for_selector("text=saved as design v")
    lat = c.get(f"{API}/rooms/{rooms['Master bedroom']['id']}/designs/latest", headers=H).json()
    check("option B saved with its style and colours", lat["finishes"] and lat.get("materials") and "wardrobe" in lat["materials"])
    c.post(f"{API}/rooms/{rooms['Kitchen']['id']}/designs/generate", json={"catalogue_filter_in_stock": False}, headers=H)
    g = c.post(f"{API}/rooms/{rooms['Kitchen']['id']}/designs/generate", json={"catalogue_filter_in_stock": False}, headers=H).json()
    c.post(f"{API}/rooms/{rooms['Kitchen']['id']}/designs", json={"objects": g["objects"]}, headers=H).raise_for_status()

    # 3 · Colours & laminates: library upload, then the wardrobe shutters
    page.goto(f"{WEB}/design/finishes"); page.get_by_role("tab", name="Material library").click()
    f = page.get_by_test_id("material-form")
    f.get_by_label("Material name").fill(f"Walnut Royale {RUN}"); f.get_by_label("Material code").fill(f"WR-{RUN}"); f.get_by_label("Material brand").fill("Merino")
    f.get_by_label("Material finish").select_option("SUEDE"); f.get_by_label("Material photo").set_input_files(sheet)
    f.get_by_role("button", name="Add to library").click(); page.wait_for_selector(f"[data-material='Walnut Royale {RUN}'] img")
    check("laminate sheet in the library with its photo", page.locator(f"[data-material='Walnut Royale {RUN}'] img").count() == 1)
    page.get_by_role("tab", name="Room finishes").click(); pick("Master bedroom")
    page.get_by_test_id("finish-groups").wait_for()
    page.get_by_label("Material for Wardrobe shutters").select_option(label=next(o for o in page.get_by_label("Material for Wardrobe shutters").locator("option").all_inner_texts() if o.startswith(f"Walnut Royale {RUN}")))
    page.get_by_test_id("room-preview-3d").locator("canvas").wait_for(); page.wait_for_timeout(5000)
    page.screenshot(path=f"{SHOTS}/finishes.png", full_page=True)
    check("3D preview of the room with the laminate", page.get_by_test_id("room-preview-3d").locator("canvas").count() == 1)
    page.get_by_role("button", name="Save for this room").click(); page.wait_for_selector("text=Saved as a new design version")
    mats = c.get(f"{API}/rooms/{rooms['Master bedroom']['id']}/materials", headers=H).json()
    check("wardrobe shutters saved with the laminate", next(x for x in mats["schedule"] if x["group"] == "wardrobe")["material"] == f"Walnut Royale {RUN}")
    page.get_by_label("Colour for Floor").fill("#8a6a4a"); page.get_by_role("button", name="Save for every room").click(); page.wait_for_selector("text=Applied to 2 room(s)")
    k = c.get(f"{API}/rooms/{rooms['Kitchen']['id']}/materials", headers=H).json()["materials"]
    check("same floor colour for every room", k.get("floor", {}).get("colour") == "#8a6a4a")

    # 4 · the drawings name the laminate
    t = pdf_text(c.get(f"{API}/projects/{pid}/drawing-set.pdf", headers=H).content)
    check("working drawings print the laminate name + code", f"Walnut Royale {RUN}" in t and f"WR-{RUN}" in t and "FINISH SCHEDULE" in t.upper())
    page.goto(f"{WEB}/design/setup"); page.wait_for_selector("[data-step='5']")
    check("Start here shows the progress", "2 of 2 room(s) designed" in page.inner_text("main") and "have their finishes chosen" in page.inner_text("main"))

    # 5 · M46 hand-off in one click: the CAD pack (every room's DXFs + plan + drawings) and HD photos of every room
    import io, zipfile
    with page.expect_download() as dl: page.get_by_role("button", name="CAD pack — every room (ZIP)").click()
    z = zipfile.ZipFile(io.BytesIO(open(dl.value.path(), "rb").read())); names = z.namelist()
    check("CAD pack has 7 DXFs per designed room", all(sum(1 for n in names if n.startswith(f + "/") and n.endswith(".dxf")) == 7 for f in ("Master_bedroom", "Kitchen")), str(names[:6]))
    check("CAD pack has the working drawings + an index", "working-drawings.pdf" in names and "INDEX.txt" in names)
    if c.get(f"{API}/hd-render/status", headers=H).json()["ready"]:
        page.get_by_label("View From a corner").check(); page.get_by_role("button", name="Render every room").click()
        page.wait_for_selector("text=4 render(s) queued")
        page.wait_for_selector("[data-testid=render-counts]:has-text('4 waiting')")
        check("every room queued for HD photos (2 rooms × 2 views)", page.locator("[data-testid=home-renders] [data-job=QUEUED]").count() == 4)
        page.get_by_role("button", name="Render every room").click(); page.wait_for_selector("text=Nothing new to render")
        check("rooms already queued are not queued twice", "already queued" in page.inner_text("[data-testid=home-renders]"))
        for j in c.get(f"{API}/projects/{pid}/hd-renders", headers=H).json():
            if j["status"] == "QUEUED": c.post(f"{API}/render-jobs/{j['id']}/cancel", headers=H)
    else: print("SKIP HD photos of every room (Blender not installed)")
    page.screenshot(path=os.path.join(SHOTS, "handoff.png"), full_page=True)
    check("no page errors", not problems, "; ".join(problems[:5]))
    br.close()

print(f"\n{'ALL PASSED' if not fails else f'{len(fails)} FAILED: ' + ', '.join(fails)}")
sys.exit(1 if fails else 0)
