"""M47 layouts in L-shaped / notched rooms: the generator also backs units onto a notch's INNER walls (a rectangle room is planned exactly as
before), every 'which wall is behind this unit' rule (layouts, concept, electrical, HD render, 3D) measures to the real wall, and a feature
wall is never put on an outer side the anchor unit isn't standing against."""
from app.main import SEED_FURNITURE
from app.services import concept, layouts, mep, shape as shp
from app.services.geometry import Room, back_wall, validate, wall_lines

CAT = [dict(sku=s, name=n, category=c, length_mm=l, width_mm=w, height_mm=h, price=p, style=(more + [None])[0], mount_mm=(more + [None, None])[1]) for s, n, c, l, w, h, p, _, *more in SEED_FURNITURE]


def doors(L, W, sh, walls):
    out = []
    for wall in walls:
        for off in range(200, 6000, 100):
            o = {"kind": "DOOR", "wall": wall, "offset": off, "width": 900, "height": 2100, "sill": 0, "swing": "INWARD_LEFT", "label": f"Door {wall}"}
            try: o.update(shp.resolve_opening(L, W, sh, o)); out.append(o); break
            except shp.ShapeError: pass
    return out


def L_room(L, W, cuts, door_walls=(), H=2900):
    sh = shp.clean_shape(L, W, {"type": "CUTS", "cuts": cuts})
    return Room(L, W, H, shape=sh, openings=doors(L, W, sh, door_walls)), sh


def test_inner_walls_of_a_notched_room():
    R, _ = L_room(6000, 4000, {"NE": [4000, 1500]})
    # box side first, then the notch's inner wall; ends at the notch are moved out by the 50 mm corner gap (a unit may run up to them)
    assert layouts.segments(R, "N") == [(4000.0, 0.0, 2050.0), (2500.0, 1950.0, 6000.0)]
    assert layouts.segments(R, "E") == [(6000.0, 0.0, 2550.0), (2000.0, 2450.0, 4000.0)]
    assert layouts.segments(R, "S") == [(0.0, 0.0, 6000.0)]
    assert layouts.segments(Room(4000, 3000), "N") == [(3000, 0.0, 4000)]                      # rectangle: unchanged
    # a 3 m unit only fits along the notch's inner wall (the outer north wall is 2 m long)
    p = layouts.Plan(R, "STORE")
    o = layouts.place_on_walls(p, "storage", [dict(sku="X", name="Long unit", category="Storage", length_mm=3000, width_mm=450, height_mm=900, price=1)], ["N"])
    assert o and o.y + o.width == 2500 - layouts.G and o.x >= 2000 and validate(R, p.objs)["valid"]
    assert layouts.wall_of(R, o) == "N"


def test_back_wall_measures_to_the_real_wall():
    outline = shp.outline(6000, 4000, shp.clean_shape(6000, 4000, {"type": "CUTS", "cuts": {"NE": [4000, 1500]}}))
    # a unit backed onto the notch's inner wall at y=2500, far from the outer south side: without the outline it looked 'south'
    assert back_wall(3000, 1950, 2000, 500, 6000, 4000) != "N"
    assert back_wall(3000, 1950, 2000, 500, 6000, 4000, outline) == "N"
    assert back_wall(50, 50, 2000, 600, 6000, 4000, outline) == "S"                          # ordinary units unchanged
    assert {(s, l) for s, l, *_ in wall_lines(outline)} == {("S", 0), ("E", 6000), ("N", 2500), ("E", 2000), ("N", 4000), ("W", 0)}


def test_living_room_uses_the_notch_when_the_outer_walls_are_taken():
    # 4.2 x 4.2 m with a 1.8 m square notch: doors on the north and south sides leave no outer wall for a sofa + TV pair
    R, sh = L_room(4200, 4200, {"NW": [1800, 1800]}, ("N", "S"))
    out = layouts.plan(R, "LIVING", CAT)
    cats = {o.category for o in out["objects"]}
    assert {"Sofa", "TV Unit"} <= cats, out["notes"]
    assert validate(R, out["objects"])["valid"]
    outline = shp.outline(4200, 4200, sh)
    for o in out["objects"]:
        if o.id in out["walls"]:                                    # every unit's back is on the wall the planner put it against
            assert back_wall(o.x, o.y, o.length, o.width, 4200, 4200, outline) == out["walls"][o.id], (o.id, o.x, o.y)


def test_rectangular_rooms_are_planned_exactly_as_before():
    out = layouts.plan(Room(4250, 3600, 2750), "BEDROOM", CAT)
    assert [(o.id, o.x, o.y, o.length, o.width) for o in out["objects"]] == [("bed", 1160, 1520, 1930, 2030), ("wardrobe", 50, 50, 2700, 600)]


def test_feature_wall_and_bed_sockets_follow_a_bed_on_the_inner_wall():
    sh = shp.clean_shape(6000, 4000, {"type": "CUTS", "cuts": {"NE": [4000, 1500]}}); outline = shp.outline(6000, 4000, sh)
    bed = {"id": "bed", "name": "Bed", "category": "Bed", "x": 3000, "y": 420, "length": 1930, "width": 2030, "height": 1000}   # head on y=2450 (inner wall)
    f = concept.concept("BEDROOM", 6000, 4000, 2900, [bed], [], "modern", outline)
    assert not f.get("accent") or f["accent"]["wall"] != "S"                        # never behind the foot of the bed
    a = f["accent"]
    assert a["wall"] != "N" or a["to"] <= 2000                                        # only on the part of the outer north side that is a real wall
    pts = [p for p in mep.electrical(6000, 4000, 2900, [bed], [], outline)["points"] if "Bedside" in p["label"]]
    assert pts and all(abs(p["y"] - 2450) < 1 for p in pts)                          # sockets at the headboard


def test_inner_walls_get_their_own_elevation():
    sh = shp.clean_shape(6000, 4000, {"type": "CUTS", "cuts": {"NE": [4000, 1500]}}); outline = shp.outline(6000, 4000, sh)
    shell = {"shape": sh, "outline": outline, "ceiling": None, "structures": []}
    edges = shp.edges(6000, 4000, sh)
    inner_n = next(e for e in edges if e["y0"] == e["y1"] == 2500)                   # the notch's inner north-facing wall
    win = {"kind": "WINDOW", "edge": inner_n["i"], "offset": 1000, "width": 1200, "height": 1350, "sill": 750, "label": "Window 2"}
    win.update(shp.resolve_opening(6000, 4000, sh, win))
    unit = {"name": "Sideboard", "category": "Crockery", "x": 2200, "y": 2050, "length": 1500, "width": 450, "height": 900}   # back on y=2500
    els = mep.elevations(6000, 4000, 2900, [unit], [win], shell)
    assert [e["wall"] for e in els][:4] == ["NORTH", "EAST", "SOUTH", "WEST"]
    n2 = next(e for e in els if e["wall"] == "NORTH_2")
    assert n2["inner"] and n2["length"] == 4000 and n2["height"] == 2900
    assert [(i["name"], i["x"], i["length"]) for i in n2["items"]] == [("Sideboard", 200, 1500)]       # 2200 - 2000 from the left (west) end
    assert len(n2["openings"]) == 1 and n2["openings"][0]["width"] == 1200
    assert any(e["wall"] == "EAST_2" for e in els)                                          # the notch's other side
    assert not any(i["name"] == "Sideboard" for e in els[:4] for i in e["items"])           # not on the outer north elevation
