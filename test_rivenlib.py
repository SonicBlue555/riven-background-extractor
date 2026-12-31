"""Self-check for rivenlib / extract_riven on synthetic Mohawk data (no game data needed).

Run with any Python 3:  python test_rivenlib.py
"""
import json
import os
import struct
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rivenlib
import extract_riven
import make_gallery
import run_riven

CARD_W, CARD_H = 608, 392


def make_mhk(resources):
    """Build a minimal Mohawk v1 archive from {tag: {id: bytes}}."""
    tags = list(resources.keys())
    buf = bytearray(28)
    buf += struct.pack(">HH", 0, len(tags))  # string table offset 0, type count
    type_pos = len(buf)
    buf += b"\0" * (8 * len(tags))
    type_entries = []
    file_entries = []
    for tag in tags:
        res = resources[tag]
        ids = sorted(res)
        name_off = len(buf) - 28
        buf += struct.pack(">H", 0)  # no names
        res_off = len(buf) - 28
        buf += struct.pack(">H", len(ids))
        for rid in ids:
            file_entries.append((tag, rid, res[rid]))
            buf += struct.pack(">HH", rid, len(file_entries))
        type_entries.append((tag, res_off, name_off))
    ft_pos = len(buf)
    buf += struct.pack(">I", len(file_entries))
    ft_entry_pos = len(buf)
    buf += b"\0" * (10 * len(file_entries))
    # Data blobs after the file table
    blobs = []
    for i, (tag, rid, data) in enumerate(file_entries):
        off = len(buf)
        buf += data
        size = len(data)
        struct.pack_into(">IHBBH", buf, ft_entry_pos + i * 10,
                         off, size & 0xFFFF, (size >> 16) & 0xFF, 0, 0)
    for i, (tag, res_off, name_off) in enumerate(type_entries):
        struct.pack_into(">4sHH", buf, type_pos + i * 8, tag.encode("latin1"), res_off, name_off)
    total = len(buf)
    struct.pack_into(">4sI4sHHIIHH", buf, 0, b"MHWK", total - 8, b"RSRC", 0x100, 0,
                     total, 28, ft_pos - 28, 10 * len(file_entries))
    return bytes(buf)


def make_palette():
    pal = bytearray()
    for i in range(256):
        r = i
        g = (i * 2 + 1) & 0xFF
        b = (i * 3 + 2) & 0xFF
        pal += bytes((b, g, r))  # tBMP palette is BGR
    return bytes(pal)


def make_tbmp_compressed(w, h, stream, palette):
    bpr = w
    head = struct.pack(">HHhHHBB", w, h, bpr, 0x040A, 0x0304, 0x18, 0xFF)
    return head + palette + struct.pack(">I", bpr * h) + stream + b"\0"


def make_tbmp_raw8(w, h, rows, palette):
    if len(rows) % 2:
        rows += b"\0"
    head = struct.pack(">HHhHHBB", w, h, w, 0x000A, 0x0304, 0x18, 0xFF)
    return head + palette + rows


def make_tbmp_raw24(w, h, bgr_rows):
    # raw 24bpp BGR, bytesPerRow = w*3 rounded up to even
    bpr = w * 3
    if bpr % 2:
        bpr += 1
    head = struct.pack(">HHhH", w, h, bpr, 0x0004)
    out = bytearray(head)
    for y in range(h):
        row = bgr_rows[y]
        out += row + b"\0" * (bpr - len(row))
    return bytes(out)


def make_script(cmd_count, cmd_bytes):
    return struct.pack(">H", cmd_count) + cmd_bytes


def simple_cmd(typ, *args):
    return struct.pack(">HH", typ, len(args)) + b"".join(struct.pack(">H", a) for a in args)


def switch_cmd(var, branches):
    out = struct.pack(">HHHH", 8, 2, var, len(branches))
    for val, script in branches:
        out += struct.pack(">H", val) + script
    return out


def make_card(scripts, name_id=0xFFFF, zip_mode=0):
    out = bytearray(struct.pack(">HHH", name_id, zip_mode, len(scripts)))
    for stype, script in scripts:
        out += struct.pack(">H", stype) + script
    return bytes(out)


def make_plst(records):
    out = bytearray(struct.pack(">H", len(records)))
    for idx, tid, l, t, r, b in records:
        out += struct.pack(">6H", idx, tid, l, t, r, b)
    return bytes(out)


def make_name_list(names):
    n = len(names)
    offsets, strings, pos = [], bytearray(), 0
    for s in names:
        b = s.encode("latin1") + b"\0"
        offsets.append(pos)
        strings += b
        pos += len(b)
    out = bytearray(struct.pack(">H", n))
    out += struct.pack(">%dH" % n, *offsets)
    out += struct.pack(">%dH" % n, *range(n))
    out += strings
    return bytes(out)


def make_hspt():
    # one hotspot with a 2-command script: transition (18) + changeCard(2)
    script = make_script(2, simple_cmd(18, 13) + simple_cmd(2, 2))
    hs = struct.pack(">H", 1)
    hs += struct.pack(">Hh4hHHHhH", 1, 0, 0, 0, 74, 392, 0, 0x0BB9, 1, -1, 0)
    hs += struct.pack(">H", 1) + struct.pack(">H", 0) + script
    return hs


def stack_cmd(stack_id, global_card):
    # changeStack (27): argc=2, stack id, global card id (u32)
    return struct.pack(">HHHI", 27, 2, stack_id, global_card)


def make_hspt_items(items):
    """Build HSPT from [(blst_id, name_id, (l,t,r,b), [(script_type, script)])]."""
    out = bytearray(struct.pack(">H", len(items)))
    for blst_id, name_id, (l, t, r, b), scripts in items:
        out += struct.pack(">Hh4hHHHhH", blst_id, name_id, l, t, r, b, 0, 0x0BB9, 1, -1, 0)
        out += struct.pack(">H", len(scripts))
        for stype, sc in scripts:
            out += struct.pack(">H", stype) + sc
    return bytes(out)


def make_rmap(globals_by_local):
    return struct.pack(">%dI" % len(globals_by_local), *globals_by_local)


def palette_rgb(idx):
    return (idx, (idx * 2 + 1) & 0xFF, (idx * 3 + 2) & 0xFF)


def read_png(path):
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, w, h = 8, b"", None, None
    while pos < len(data):
        n = struct.unpack_from(">I", data, pos)[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if tag == b"IHDR":
            w, h, depth, ctype = struct.unpack_from(">IIBB", body, 0)
            assert depth == 8 and ctype == 2
        elif tag == b"IDAT":
            idat += body
        elif tag == b"IEND":
            break
    raw = zlib.decompress(idat)
    stride = w * 3 + 1
    rows = [raw[y * stride + 1:(y + 1) * stride] for y in range(h)]
    for y in range(h):
        assert raw[y * stride] == 0
    return w, h, rows


def test_tbmp():
    pal = make_palette()
    # Opcode 0x10 test stream (16 output bytes) - exercises the duplet+literal
    # subcommand plus literal/repeat main opcodes.
    stream = bytes([
        0x01, 10, 20,             # literal duplet
        0xC1, 0x10, 30,           # 1 subcommand: 0x10 -> [10, 30]
        0x02, 40, 50, 60, 70,     # 2 literal duplets
        0x01, 80, 90,             # literal duplet
        0xC1, 0x40, 11,           # subcommand 0x40 -> [11, 90]
        0x02, 100, 110, 120, 130, # 2 literal duplets
        0x00,
    ])
    tb = make_tbmp_compressed(8, 2, stream, pal)
    w, h, rgb = rivenlib.decode_tbmp(tb, 0, len(tb))
    assert (w, h) == (8, 2)
    expected_idx = [10, 20, 10, 30, 40, 50, 60, 70, 80, 90, 11, 90, 100, 110, 120, 130]
    expected = b"".join(bytes(palette_rgb(i)) for i in expected_idx)
    assert rgb == expected, (list(rgb[:12]), list(expected[:12]))

    # Simple repeat opcodes 0x40+n and 0x80+n
    stream2 = bytes([0x01, 1, 2, 0x43, 0x81, 0x00])  # [1,2] + 3x[1,2] + 1x[1,2,1,2] = 12 bytes
    tb2 = make_tbmp_compressed(12, 1, stream2, pal)
    w, h, rgb2 = rivenlib.decode_tbmp(tb2, 0, len(tb2))
    assert list(rgb2) == [v for i in [1, 2] * 6 for v in palette_rgb(i)], list(rgb2)

    # Uncompressed 8bpp: 4x2 rows = [1,2,3,4] and [5,6,7,8]
    tb3 = make_tbmp_raw8(4, 2, bytes([1, 2, 3, 4, 5, 6, 7, 8]), pal)
    w, h, rgb3 = rivenlib.decode_tbmp(tb3, 0, len(tb3))
    assert (w, h) == (4, 2)
    assert rgb3 == b"".join(bytes(palette_rgb(i)) for i in range(1, 9))

    # Uncompressed 24bpp BGR: 2x1
    tb4 = make_tbmp_raw24(2, 1, [bytes((1, 2, 3, 4, 5, 6))])
    w, h, rgb4 = rivenlib.decode_tbmp(tb4, 0, len(tb4))
    assert (w, h) == (2, 1) and rgb4 == bytes((3, 2, 1, 6, 5, 4)), list(rgb4)

    # Truncated/Bad streams raise RivenDecodeError
    try:
        rivenlib.decode_tbmp(make_tbmp_compressed(8, 2, bytes([0x01, 1]), pal), 0,
                             len(make_tbmp_compressed(8, 2, bytes([0x01, 1]), pal)))
        raise AssertionError("truncated stream accepted")
    except rivenlib.RivenDecodeError:
        pass


def test_archive_and_cards():
    pal = make_palette()
    # 8x2 backdrop: row0 indices 1..8, row1 9..16
    backdrop = make_tbmp_compressed(8, 2, bytes([0x08] + list(range(1, 17)) + [0]), pal)
    # 2x2 overlay: indices 200..203
    overlay = make_tbmp_raw8(2, 2, bytes([200, 201, 202, 203]), pal)
    # extra 4x2 fallback image for card 2
    fallback_img = make_tbmp_raw8(4, 2, bytes([50, 51, 52, 53, 54, 55, 56, 57]), pal)

    load1 = make_script(1, switch_cmd(1, [
        (0, make_script(2, simple_cmd(39, 1) + simple_cmd(39, 2))),
        (1, make_script(1, simple_cmd(39, 1))),
    ]))
    card1 = make_card([(6, load1)], name_id=0)
    # card 2 has no load script calls -> defaultLoadScript draws PLST 1
    card2 = make_card([(6, make_script(0, b""))])
    # card 3 draws picture 1 in load and picture 2 in enter
    card3 = make_card([(6, make_script(1, simple_cmd(39, 1))),
                       (9, make_script(1, simple_cmd(39, 2)))])

    plst1 = make_plst([(1, 10, 0, 0, 8, 2), (2, 11, 2, 0, 4, 2)])
    plst2 = make_plst([(1, 12, 0, 0, 4, 2)])
    plst3 = make_plst([(1, 10, 0, 0, 8, 2), (2, 11, 2, 0, 4, 2)])
    mhk = make_mhk({
        "tBMP": {10: backdrop, 11: overlay, 12: fallback_img},
        "PLST": {1: plst1, 2: plst2, 3: plst3},
        "CARD": {1: card1, 2: card2, 3: card3},
        "HSPT": {1: make_hspt()},
        "NAME": {1: make_name_list(["CardOne"]), 2: make_name_list(["left", "door"])},
    })
    arc = rivenlib.MhkArchive(mhk)
    names = rivenlib.load_name_lists(arc)
    assert names["card"] == ["CardOne"] and names["hotspot"] == ["left", "door"], names
    assert rivenlib.parse_name_list(make_name_list(["\xbdchipper\xbd"])) == ["\xbdchipper\xbd"]
    assert rivenlib.clean_name("\xbdchipper\xbd") == "chipper"
    info_named = rivenlib.card_info(arc, 1, names=names)
    assert info_named["card_name"] == "CardOne" and info_named["hotspots"][0]["name"] == "left"
    assert arc.ids("PLST") == [1, 2, 3] and arc.has("tBMP", 10) and not arc.has("tBMP", 99)

    info1 = rivenlib.card_info(arc, 1)
    assert info1["default_pictures"] == [1, 2], info1["default_pictures"]
    assert rivenlib.default_picture_indices(
        rivenlib.parse_card(card1), {1: 1}) == [1]
    assert rivenlib.card_info(arc, 2)["default_pictures"] == [1]
    assert rivenlib.card_info(arc, 3)["default_pictures"] == [1, 2]
    st1 = rivenlib.card_states(arc, 1)
    assert st1 == [{"variables": {}, "pictures": [1, 2]},
                   {"variables": {"1": 1}, "pictures": [1]}], st1
    assert len(rivenlib.card_states(arc, 2)) == 1
    assert len(rivenlib.card_states(arc, 3)) == 1
    assert info1["pictures"] == [{"index": 1, "tbmp": 10, "rect": [0, 0, 8, 2]},
                                 {"index": 2, "tbmp": 11, "rect": [2, 0, 4, 2]}]
    hs = info1["hotspots"]
    assert len(hs) == 1 and hs[0]["rect"] == [0, 0, 74, 392] and hs[0]["blst_id"] == 1, hs
    assert hs[0]["links"] == [{"kind": "card", "target": 2, "conditions": [],
                               "script_type": 0, "script": "mouseDown",
                               "missing": False, "self": False}], hs[0]["links"]
    assert rivenlib.card_info(arc, 1, names=names)["hotspots"][0]["links"][0]["target"] == 2

    rgb, info = rivenlib.compose_card(arc, 1)
    assert len(rgb) == CARD_W * CARD_H * 3
    assert info["default_pictures"] == [1, 2]
    # picture 1 at (0,0): first two pixels = indices 1,2; overlay at (2,0): indices 200,201
    assert rgb[0:6] == bytes(palette_rgb(1)) + bytes(palette_rgb(2))
    assert rgb[6:12] == bytes(palette_rgb(200)) + bytes(palette_rgb(201))
    # row 1 of backdrop (indices 9..16) and overlay row 1 (202,203) at (2,1)
    off = CARD_W * 3
    assert rgb[off:off + 3] == bytes(palette_rgb(9))
    assert rgb[off + 6:off + 12] == bytes(palette_rgb(202)) + bytes(palette_rgb(203))
    # untouched pixel stays black
    assert rgb[20 * 3:20 * 3 + 3] == b"\0\0\0"
    # variables {1: 1} -> only picture 1 (overlay pixel at (2,0) stays backdrop index 3)
    rgb_alt, _ = rivenlib.compose_card(arc, 1, {1: 1})
    assert rgb_alt[6:9] == bytes(palette_rgb(3)), rgb_alt[6:9]
    # card 2 fallback picture 1 = 4x2 image at (0,0)
    rgb2, _ = rivenlib.compose_card(arc, 2)
    assert rgb2[0:3] == bytes(palette_rgb(50))
    # scripts can reference a PLST index the card does not have; skip it
    rgb_missing = rivenlib.compose_pictures(
        arc, [{"index": 1, "tbmp": 10, "rect": [0, 0, 8, 2]}], [1, 99])
    assert rgb_missing[0:3] == bytes(palette_rgb(1))


def test_extract_folder():
    pal = make_palette()
    backdrop = make_tbmp_compressed(8, 2, bytes([0x08] + list(range(1, 17)) + [0]), pal)
    overlay = make_tbmp_raw8(2, 2, bytes([200, 201, 202, 203]), pal)
    load1 = make_script(1, switch_cmd(1, [
        (0, make_script(2, simple_cmd(39, 1) + simple_cmd(39, 2))),
        (1, make_script(1, simple_cmd(39, 1))),
    ]))
    card1 = make_card([(6, load1)], name_id=0)
    mhk = make_mhk({
        "tBMP": {10: backdrop, 11: overlay},
        "PLST": {1: make_plst([(1, 10, 0, 0, 8, 2), (2, 11, 2, 0, 4, 2)])},
        "CARD": {1: card1},
        "NAME": {1: make_name_list(["\xbdTest Card\xbd"])},
    })
    with tempfile.TemporaryDirectory() as tmp:
        game = os.path.join(tmp, "Riven PC")
        os.makedirs(os.path.join(game, "DATA"))
        open(os.path.join(game, "DATA", "B_DATA.MHK"), "wb").write(mhk)
        src = rivenlib.RivenSource(game)
        loc = src.find("DATA/B_DATA.MHK")
        assert loc == ("file", os.path.join(game, "DATA", "B_DATA.MHK")), loc
        disc = rivenlib.RivenDisc(game)
        assert disc.card_ids() == [1]
        assert disc.stack_id() == "bspit"
        disc.close()
        out = os.path.join(tmp, "out")
        ok, skipped, log_path = extract_riven.extract(game, out, quiet=True)
        assert (ok, skipped) == (1, 0), (ok, skipped)
        png = os.path.join(out, "card_001.png")
        assert os.path.isfile(png)
        w, h, rows = read_png(png)
        assert (w, h) == (CARD_W, CARD_H), (w, h)
        assert rows[0][0:3] == bytes(palette_rgb(1))
        assert rows[0][6:9] == bytes(palette_rgb(200))
        manifest = json.load(open(os.path.join(out, "cards.json"), encoding="utf-8"))
        assert manifest["card_size"] == [CARD_W, CARD_H]
        assert manifest["stack"] == "bspit" and manifest["stack_name"] == "Boiler Island"
        assert len(manifest["cards"]) == 1
        c = manifest["cards"][0]
        assert c["card"] == 1 and c["default_pictures"] == [1, 2]
        assert c["card_name"] == "Test Card"
        assert c["pictures"] == [{"index": 1, "tbmp": 10, "rect": [0, 0, 8, 2]},
                                 {"index": 2, "tbmp": 11, "rect": [2, 0, 4, 2]}]
        log = open(log_path, encoding="utf-8").read()
        assert "extracted 1 card backgrounds (0 skipped)" in log, log
        # states metadata is always listed; alternate PNGs need states=True
        assert c["states"] == [
            {"name": "default", "kind": "default", "variables": {}, "pictures": [1, 2], "file": "card_001.png"},
            {"name": "alt_2", "kind": "alternate", "variables": {"1": 1}, "pictures": [1], "file": None}], c["states"]
        assert manifest["states_extracted"] is False
        # alternate state extraction
        out3 = os.path.join(tmp, "out3")
        ok3, skipped3, _ = extract_riven.extract(game, out3, quiet=True, states=True)
        assert (ok3, skipped3) == (1, 0)
        assert os.path.isfile(os.path.join(out3, "card_001_s2.png"))
        man3 = json.load(open(os.path.join(out3, "cards.json"), encoding="utf-8"))
        assert man3["states_extracted"] is True
        st3 = man3["cards"][0]["states"]
        assert st3[1]["file"] == "card_001_s2.png"
        w2, h2, rows2 = read_png(os.path.join(out3, "card_001_s2.png"))
        assert (w2, h2) == (CARD_W, CARD_H)
        # alt state only has PLST 1 -> overlay pixel at (2,0) is backdrop index 3
        assert rows2[0][6:9] == bytes(palette_rgb(3)), rows2[0][6:9]
        # --only filter
        out2 = os.path.join(tmp, "out2")
        ok2, skipped2, _ = extract_riven.extract(game, out2, only=[99], quiet=True)
        assert (ok2, skipped2) == (0, 0)
        manifest2 = json.load(open(os.path.join(out2, "cards.json"), encoding="utf-8"))
        assert manifest2["cards"] == []
        # HTML gallery builder
        gpath = make_gallery.build_gallery(out)
        html = open(gpath, encoding="utf-8").read()
        assert "Riven card gallery" in html and '"card_name": "Test Card"' in html
        assert "hotlayer" in html and "card_" in html


def test_extract_multi():
    pal = make_palette()
    backdrop = make_tbmp_compressed(8, 2, bytes([0x08] + list(range(1, 17)) + [0]), pal)
    overlay = make_tbmp_raw8(2, 2, bytes([200, 201, 202, 203]), pal)
    other = make_tbmp_raw8(8, 2, bytes(range(50, 66)), pal)

    load1 = make_script(1, switch_cmd(1, [
        (0, make_script(2, simple_cmd(39, 1) + simple_cmd(39, 2))),
        (1, make_script(1, simple_cmd(39, 1))),
    ]))
    card_b1 = make_card([(6, load1)], name_id=0)
    card_b2 = make_card([(6, make_script(0, b""))])
    hs_b1 = make_hspt_items([
        (1, 0, (0, 0, 40, 392), [(0, make_script(1, simple_cmd(2, 2)))]),
        (2, 1, (40, 0, 80, 392), [(0, make_script(1, stack_cmd(0, 50007)))]),
        (3, 2, (80, 0, 120, 392), [(0, make_script(1, stack_cmd(1, 60001)))]),
    ])
    mhk_b = make_mhk({
        "tBMP": {10: backdrop, 11: overlay},
        "PLST": {1: make_plst([(1, 10, 0, 0, 8, 2), (2, 11, 2, 0, 4, 2)]),
                 2: make_plst([(1, 10, 0, 0, 8, 2)])},
        "CARD": {1: card_b1, 2: card_b2},
        "HSPT": {1: hs_b1},
        "NAME": {1: make_name_list(["Boiler Card"]),
                 2: make_name_list(["door", "portal", "garden"]),
                 4: make_name_list(["unused", "bvar"]),
                 5: make_name_list(["tspit", "gspit"])},
        "RMAP": {1: make_rmap([0, 1001, 1002])},
    })

    card_t = make_card([(6, make_script(0, b""))], name_id=0)
    hs_t1 = make_hspt_items([
        (1, 0, (0, 0, 40, 392), [(0, make_script(1, stack_cmd(0, 1002)))]),
    ])
    mhk_t = make_mhk({
        "tBMP": {12: other},
        "PLST": {1: make_plst([(1, 12, 0, 0, 8, 2)]),
                 7: make_plst([(1, 12, 0, 0, 8, 2)])},
        "CARD": {1: card_t, 7: card_t},
        "HSPT": {1: hs_t1},
        "NAME": {1: make_name_list(["Temple Card"]),
                 2: make_name_list(["portal"]),
                 4: make_name_list(["unused", "tvar"]),
                 5: make_name_list(["bspit"])},
        "RMAP": {1: make_rmap([0, 50001, 0, 0, 0, 0, 0, 50007])},
    })
    with tempfile.TemporaryDirectory() as tmp:
        game_b = os.path.join(tmp, "disc1")
        game_t = os.path.join(tmp, "disc2")
        os.makedirs(os.path.join(game_b, "DATA"))
        os.makedirs(os.path.join(game_t, "DATA"))
        open(os.path.join(game_b, "DATA", "B_DATA.MHK"), "wb").write(mhk_b)
        open(os.path.join(game_t, "DATA", "T_DATA.MHK"), "wb").write(mhk_t)
        out = os.path.join(tmp, "merged")
        ok, skipped, log_path = extract_riven.extract_multi(
            [game_t, game_b], out, quiet=True, states=True)
        assert (ok, skipped) == (4, 0), (ok, skipped)
        for rel in ("bspit/card_001.png", "bspit/card_001_s2.png", "bspit/card_002.png",
                    "tspit/card_001.png", "tspit/card_007.png"):
            assert os.path.isfile(os.path.join(out, *rel.split("/"))), rel
        assert not os.path.exists(os.path.join(out, "card_001.png"))
        # distinct tBMPs per stack confirm each archive wrote to its own folder
        _w, _h, rows_b = read_png(os.path.join(out, "bspit", "card_002.png"))
        assert rows_b[0][0:3] == bytes(palette_rgb(1)), rows_b[0][0:3]
        _w, _h, rows_t = read_png(os.path.join(out, "tspit", "card_001.png"))
        assert rows_t[0][0:3] == bytes(palette_rgb(50)), rows_t[0][0:3]
        _w, _h, rows_alt = read_png(os.path.join(out, "bspit", "card_001_s2.png"))
        assert rows_alt[0][6:9] == bytes(palette_rgb(3)), rows_alt[0][6:9]

        man = json.load(open(os.path.join(out, "cards.json"), encoding="utf-8"))
        assert list(man["stacks"]) == ["bspit", "tspit"], list(man["stacks"])
        assert man["stacks"]["bspit"]["name"] == "Boiler Island"
        assert man["stacks"]["tspit"]["name"] == "Temple Island"
        assert man["stacks"]["bspit"]["names"]["stack"] == ["tspit", "gspit"]
        assert man["states_extracted"] is True
        assert [(c["stack"], c["card"]) for c in man["cards"]] == [
            ("bspit", 1), ("bspit", 2), ("tspit", 1), ("tspit", 7)]
        cards = {(c["stack"], c["card"]): c for c in man["cards"]}
        b1 = cards[("bspit", 1)]
        assert b1["states"][0]["file"] == "bspit/card_001.png"
        assert b1["states"][1]["file"] == "bspit/card_001_s2.png"
        assert b1["states"][1]["variables"] == {"1": 1}
        lks = [lk for h in b1["hotspots"] for lk in h["links"]]
        assert lks[0]["kind"] == "card" and lks[0]["target"] == 2 and not lks[0]["missing"]
        assert lks[1]["kind"] == "stack" and lks[1]["stack"] == "tspit"
        assert lks[1]["resolved"] is True and lks[1]["target_card"] == 7, lks[1]
        assert lks[2]["kind"] == "stack" and lks[2]["stack"] == "gspit"
        assert lks[2]["resolved"] is False and "target_card" not in lks[2], lks[2]
        t1 = cards[("tspit", 1)]
        tl = [lk for h in t1["hotspots"] for lk in h["links"]]
        assert tl[0]["stack"] == "bspit" and tl[0]["resolved"] is True and tl[0]["target_card"] == 2, tl
        assert "extracted 4 card backgrounds (0 skipped)" in open(log_path, encoding="utf-8").read()

        # merged gallery HTML embeds per-stack metadata and prefixed paths
        gpath = make_gallery.build_gallery(out)
        html = open(gpath, encoding="utf-8").read()
        assert '"stacks": {' in html and '"stack": "tspit"' in html
        assert '"target_card": 7' in html and '"file": "bspit/card_001.png"' in html
        assert 'id="stackfilter"' in html

        # CLI --out multi-disc mode
        out_cli = os.path.join(tmp, "cli")
        rc = extract_riven.main(["extract_riven.py", game_b, game_t, "--out", out_cli, "--only", "1"])
        assert rc == 0
        man_cli = json.load(open(os.path.join(out_cli, "cards.json"), encoding="utf-8"))
        assert [(c["stack"], c["card"]) for c in man_cli["cards"]] == [("bspit", 1), ("tspit", 1)]
        cli_b1 = man_cli["cards"][0]
        cli_lks = [lk for h in cli_b1["hotspots"] for lk in h["links"]]
        assert cli_lks[1]["resolved"] is True and cli_lks[1]["target_card"] == 7

        # duplicate stack sources are rejected
        try:
            extract_riven.extract_multi([game_b, game_b], os.path.join(tmp, "dup"))
            raise AssertionError("duplicate stack accepted")
        except ValueError as e:
            assert "bspit" in str(e)

        # one-step launcher: extract all stacks, then build gallery automatically
        prog = []
        out_run = os.path.join(tmp, "run_all")
        res = run_riven.run_pipeline(
            [game_b, game_t], out_run, states=True,
            progress=lambda phase, done, total, text: prog.append((phase, done, total)))
        assert (res["extracted"], res["skipped"]) == (4, 0), res
        assert (res["stacks"], res["cards"]) == (2, 4), res
        assert (res["links"], res["resolved_links"]) == (4, 3), res
        assert res["out_dir"] == os.path.abspath(out_run)
        assert res["gallery"] and os.path.isfile(res["gallery"]), res
        html = open(res["gallery"], encoding="utf-8").read()
        assert "Riven card gallery" in html and '"stack": "tspit"' in html
        assert ("gallery", 0, 0) in prog, prog
        assert any(p[0] == "extract" and p[1] > 0 for p in prog), prog
        # gallery failure is reported instead of losing the extracted cards
        orig_build = make_gallery.build_gallery

        def boom(*_args, **_kwargs):
            raise RuntimeError("gallery boom")

        make_gallery.build_gallery = boom
        try:
            out_err = os.path.join(tmp, "run_err")
            res_err = run_riven.run_pipeline(game_t, out_err)
        finally:
            make_gallery.build_gallery = orig_build
        assert res_err["extracted"] == 2 and res_err["gallery"] is None, res_err
        assert "gallery boom" in res_err["gallery_error"], res_err
        assert os.path.isfile(os.path.join(out_err, "cards.json"))
        res_no = run_riven.run_pipeline(game_t, os.path.join(tmp, "run_no"), make_gallery=False)
        assert res_no["gallery"] is None and res_no["gallery_error"] is None
        assert not os.path.exists(os.path.join(tmp, "run_no", "gallery.html"))

        # CLI: multi-disc --out builds the merged gallery; single source defaults
        # to <source folder>/backgrounds; --no-gallery skips gallery.html
        out_cli_run = os.path.join(tmp, "run_cli")
        rc = run_riven.main(["run_riven.py", game_b, game_t, "--out", out_cli_run,
                             "--only", "1", "--states"])
        assert rc == 0
        man_run = json.load(open(os.path.join(out_cli_run, "cards.json"), encoding="utf-8"))
        assert [(c["stack"], c["card"]) for c in man_run["cards"]] == [("bspit", 1), ("tspit", 1)]
        assert os.path.isfile(os.path.join(out_cli_run, "bspit", "card_001_s2.png"))
        assert os.path.isfile(os.path.join(out_cli_run, "gallery.html"))
        rc = run_riven.main(["run_riven.py", game_t])
        assert rc == 0
        default_out = os.path.join(game_t, "backgrounds")
        assert os.path.isfile(os.path.join(default_out, "gallery.html"))
        man_default = json.load(open(os.path.join(default_out, "cards.json"), encoding="utf-8"))
        assert list(man_default["stacks"]) == ["tspit"], man_default["stacks"]
        out_ng = os.path.join(tmp, "run_ng")
        rc = run_riven.main(["run_riven.py", game_t, out_ng, "--no-gallery"])
        assert rc == 0
        assert os.path.isfile(os.path.join(out_ng, "cards.json"))
        assert not os.path.exists(os.path.join(out_ng, "gallery.html"))
        assert run_riven.main(["run_riven.py", "--help"]) == 0
        assert run_riven.main(["run_riven.py", os.path.join(tmp, "missing.iso")]) == 1
        assert run_riven.main(["run_riven.py", game_t, "--only", "x"]) == 1
        assert run_riven.main(["run_riven.py", game_b, game_b, game_b]) == 1

        # GUI flow (dialogs stubbed): summary dialog + optional gallery open
        gui_msgs = []
        opened = []
        saved = (run_riven._ask_sources, run_riven._progress_ui, run_riven._message,
                 run_riven._ask_yes_no, run_riven.webbrowser.open)
        try:
            run_riven._ask_sources = lambda: ([game_b, game_t], os.path.join(tmp, "gui_out"))
            run_riven._progress_ui = lambda: (None, lambda *_a: None)
            run_riven._message = lambda text, error=False: gui_msgs.append((text, error))
            run_riven._ask_yes_no = lambda title, text: True
            run_riven.webbrowser.open = lambda url: opened.append(url) or True
            rc = run_riven._run_gui()
        finally:
            (run_riven._ask_sources, run_riven._progress_ui, run_riven._message,
             run_riven._ask_yes_no, run_riven.webbrowser.open) = saved
        assert rc == 0 and gui_msgs and not gui_msgs[0][1], gui_msgs
        assert "Extracted 4 card backgrounds (0 skipped)" in gui_msgs[0][0], gui_msgs
        assert "Stacks: 2  -  Cards: 4" in gui_msgs[0][0], gui_msgs
        assert "Gallery: " in gui_msgs[0][0], gui_msgs
        assert opened and opened[0].startswith("file:///") and "gallery.html" in opened[0], opened
        assert os.path.isfile(os.path.join(tmp, "gui_out", "gallery.html"))


def test_layered_and_multistack():
    pal = make_palette()
    backdrop = make_tbmp_compressed(8, 2, bytes([0x08] + list(range(1, 17)) + [0]), pal)
    other = make_tbmp_raw8(8, 2, bytes(range(50, 66)), pal)
    j1 = make_mhk({
        "tBMP": {10: backdrop},
        "PLST": {1: make_plst([(1, 10, 0, 0, 8, 2)])},
        "CARD": {1: make_card([(6, make_script(1, simple_cmd(39, 1)))], name_id=0)},
    })
    card_j2 = make_card([(6, make_script(1, simple_cmd(39, 1)))], name_id=1)
    j2 = make_mhk({
        "tBMP": {11: other},
        "PLST": {2: make_plst([(1, 11, 0, 0, 8, 2), (2, 10, 2, 0, 4, 2)])},
        "CARD": {2: card_j2},
        "NAME": {1: make_name_list(["Jungle One", "Jungle Two"]),
                 5: make_name_list(["bspit"])},
        "RMAP": {1: make_rmap([0, 1001, 1002])},
    })
    # 1.02 patch overrides card 2's CARD: adds a switch state drawing PLST 2
    # (whose tBMP 10 lives back in J_DATA1)
    card_patch = make_card([(6, make_script(1, switch_cmd(7, [
        (0, make_script(1, simple_cmd(39, 1))),
        (1, make_script(1, simple_cmd(39, 2))),
    ])))], name_id=1)
    j3 = make_mhk({"CARD": {2: card_patch}})
    with tempfile.TemporaryDirectory() as tmp:
        game_j = os.path.join(tmp, "disc_j")
        os.makedirs(os.path.join(game_j, "DATA"))
        os.makedirs(os.path.join(game_j, "ALL"))
        open(os.path.join(game_j, "DATA", "J_DATA1.MHK"), "wb").write(j1)
        open(os.path.join(game_j, "DATA", "J_DATA2.MHK"), "wb").write(j2)
        open(os.path.join(game_j, "ALL", "J_DATA3.MHK"), "wb").write(j3)

        disc = rivenlib.RivenDisc(game_j)
        assert disc.stack_id() == "jspit", disc.stack_id()
        assert disc.main.name == "J_DATA3.MHK+J_DATA2.MHK+J_DATA1.MHK", disc.main.name
        assert disc.card_ids() == [1, 2]
        arc = disc.main
        names = rivenlib.load_name_lists(arc)
        assert names["card"] == ["Jungle One", "Jungle Two"]
        assert rivenlib.card_states(arc, 2) == [
            {"variables": {}, "pictures": [1]},
            {"variables": {"7": 1}, "pictures": [2]}], rivenlib.card_states(arc, 2)
        rgb1, info1 = rivenlib.compose_card(arc, 1, names=names)
        assert info1["card_name"] == "Jungle One" and rgb1[0:3] == bytes(palette_rgb(1))
        rgb2, _ = rivenlib.compose_card(arc, 2)
        assert rgb2[0:3] == bytes(palette_rgb(50)), rgb2[0:3]
        # patched state draws PLST 2 record index 2 -> tBMP 10 stored in J_DATA1
        # (placed at x=2, so card x=4 shows source pixel index 3)
        rgb_alt, _ = rivenlib.compose_card(arc, 2, {7: 1})
        assert rgb_alt[12:15] == bytes(palette_rgb(3)), rgb_alt[12:15]
        assert rgb_alt[0:3] == b"\0\0\0", rgb_alt[0:3]
        disc.close()

        out = os.path.join(tmp, "merged_j")
        ok, skipped, _log = extract_riven.extract_multi([game_j], out, quiet=True, states=True)
        assert (ok, skipped) == (2, 0), (ok, skipped)
        man = json.load(open(os.path.join(out, "cards.json"), encoding="utf-8"))
        assert list(man["stacks"]) == ["jspit"] and man["states_extracted"] is True
        cards = {c["card"]: c for c in man["cards"]}
        assert [s["file"] for s in cards[2]["states"]] == [
            "jspit/card_002.png", "jspit/card_002_s2.png"]
        _w, _h, rows = read_png(os.path.join(out, "jspit", "card_002_s2.png"))
        assert rows[0][12:15] == bytes(palette_rgb(3)) and rows[0][0:3] == b"\0\0\0", rows[0][0:15]

        # three independent stacks on one source (Disc 5 layout: O/P/R_DATA)
        game5 = os.path.join(tmp, "disc5")
        os.makedirs(os.path.join(game5, "DATA"))

        def one_card_archive(tid, idx):
            img = make_tbmp_raw8(8, 2, bytes([idx] * 16), pal)
            return make_mhk({
                "tBMP": {tid: img},
                "PLST": {1: make_plst([(1, tid, 0, 0, 8, 2)])},
                "CARD": {1: make_card([(6, make_script(1, simple_cmd(39, 1)))])},
            })

        open(os.path.join(game5, "DATA", "O_DATA.MHK"), "wb").write(
            one_card_archive(20, 70) + b"\0" * 512)
        open(os.path.join(game5, "DATA", "P_DATA.MHK"), "wb").write(one_card_archive(21, 71))
        open(os.path.join(game5, "DATA", "R_DATA.MHK"), "wb").write(one_card_archive(22, 72))
        d5 = rivenlib.RivenDisc(game5)
        assert d5.stack_id() == "ospit" and d5.card_ids() == [1], d5.stack_id()
        d5.close()
        out5 = os.path.join(tmp, "merged5")
        ok5, skipped5, _ = extract_riven.extract_multi([game5], out5, quiet=True)
        assert (ok5, skipped5) == (3, 0), (ok5, skipped5)
        man5 = json.load(open(os.path.join(out5, "cards.json"), encoding="utf-8"))
        assert list(man5["stacks"]) == ["ospit", "pspit", "rspit"]
        for sid, idx in (("ospit", 70), ("pspit", 71), ("rspit", 72)):
            _w, _h, rows = read_png(os.path.join(out5, sid, "card_001.png"))
            assert rows[0][0:3] == bytes(palette_rgb(idx)), (sid, rows[0][0:3])
        # one-step pipeline on a single multi-stack disc extracts all three stacks
        out5_run = os.path.join(tmp, "run5")
        res5 = run_riven.run_pipeline(game5, out5_run)
        assert (res5["extracted"], res5["stacks"], res5["cards"]) == (3, 3, 3), res5
        assert res5["gallery"] and os.path.isfile(res5["gallery"])
        man5_run = json.load(open(os.path.join(out5_run, "cards.json"), encoding="utf-8"))
        assert list(man5_run["stacks"]) == ["ospit", "pspit", "rspit"], man5_run["stacks"]


def main():
    test_tbmp()
    test_archive_and_cards()
    test_extract_folder()
    test_extract_multi()
    test_layered_and_multistack()
    print("test_rivenlib OK")


if __name__ == "__main__":
    main()
