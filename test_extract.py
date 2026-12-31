"""Real-data checks for the Riven extractor (Discs 1-5, each optional after Disc 1).

Takes Riven disc images (.iso) or extracted disc folders as arguments or from
RIVEN_ISO / RIVEN_SOURCE (Disc 1), RIVEN_ISO2 / RIVEN_SOURCE2 (Disc 2), and
RIVEN_ISO3..5 / RIVEN_SOURCE3..5 (Discs 3-5); no game data is included and
there is no built-in path.  Optional discs check their stack metadata and
sample card hashes; Discs 1+2 check merged cross-stack link resolution, and all
five together check the complete merged 8-stack extraction and link graph.

    python test_extract.py "<disc1.iso>" ["<disc2.iso>" ... "<disc5.iso>"]
"""
import hashlib
import json
import os
import struct
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rivenlib
import extract_riven
import run_riven

SAMPLE_HASHES = {
    1: "18182d0391593e15aa557a05846563d69ba423bca6c8e722da03457a1ebc1bf1",
    4: "7cd0ad0e388ecaaaa01e7495b427969193e01b771ce546c5e918ee448ca0e849",
    6: "1c023417edc3ef27e5b3a322088440fa49d98ab94fe7d4eaacf525af43faf694",
    10: "c19b46068669c4b85e3eb159906d8aac6782fba54571f79a19b959430054911d",
    35: "a715e73cc86828f0f992c502fb0c58ffc2a9fe90ee6f976aee2231354810efaf",
    498: "8fe98a9a12c071d40e2c562c7e675ff6ef2d646d856e4f4784f65af0c1fafe00",
}

SAMPLE_HASHES_DISC2 = {
    1: "f960a699802863dded75898727b3afc08405bcf38f370bbd1c37a98fe30a20d9",
    45: "02b65b5004d0acbc3a9ff92d71ede34645e0525a5b1f1d8a7a846a38341e8516",
    55: "b1cf6a473e18ceeea2e89288c188b89d35e0b94ab877d13f5e6428112da26a84",
    455: "ca69cfae3dda6976fa89a8fa5371d032954d249b9a9e321d5faef1dc4e0e6660",
}

SAMPLE_HASHES_DISC3 = {
    1: "6467a769cc2cfd58e68cf1c7c05946da39c8c736212d60392505a78b935dc7fc",
    4: "3f4332a1a62f60dd9ad1c99b73c73c86987591c6747d518d7e9e7465bf39144e",
    255: "c045d56a3fd290358b7cc17094ea117a7124512a6f97cc69ef0c07dd6c898fea",
    815: "d631fd0ab3bf64a50811c7bf955b574e745b3c9926b9f5fe28fd20f102f29914",
}

SAMPLE_HASHES_DISC4 = {
    1: "c12c8e89bbe59850f0688f8236dbe1be3a59fb11dc62fd713a328402af2aa5bb",
    267: "d631fd0ab3bf64a50811c7bf955b574e745b3c9926b9f5fe28fd20f102f29914",
}

SAMPLE_HASHES_DISC5 = {
    "ospit": "46f5b2054d9c0bda84423be949d79fad1083fca4113ac2dfae79bec878a11405",
    "pspit": "722c9d6da78b4dc7b385a40a4c609a43908992c0235aeda1bea05238805d2c17",
    "rspit": "d631fd0ab3bf64a50811c7bf955b574e745b3c9926b9f5fe28fd20f102f29914",
}

ALL_STACKS = ["aspit", "bspit", "gspit", "jspit", "ospit", "pspit", "rspit", "tspit"]


def read_png_rgb(path):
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
    out = bytearray()
    for y in range(h):
        assert raw[y * stride] == 0
        out += raw[y * stride + 1:(y + 1) * stride]
    return w, h, bytes(out)


def check_disc2(source, source2):
    """Disc 2 (Temple Island) metadata plus merged Disc 1+2 extraction checks."""
    d2 = rivenlib.RivenDisc(source2)
    try:
        assert d2.stack_id() == "tspit"
        assert len(d2.card_ids()) == 547, len(d2.card_ids())
        assert len(d2.main.ids("tBMP")) == 1157
        assert rivenlib.STACK_INFO[d2.stack_id()][0] == "Temple Island"
        rmap2 = rivenlib.parse_rmap(d2.main)
        assert len(rmap2) == 551 and rmap2[437] == 84944
        names2 = rivenlib.load_name_lists(d2.main)
        assert names2["stack"] == ["jspit", "ospit", "bspit"], names2["stack"]
        assert rivenlib.card_info(d2.main, 45, names=names2)["card_name"] == "tmag1"
        for card, sha in SAMPLE_HASHES_DISC2.items():
            rgb, _info = rivenlib.compose_card(d2.main, card)
            assert hashlib.sha256(rgb).hexdigest() == sha, (card, hashlib.sha256(rgb).hexdigest())
        total_states = sum(len(rivenlib.card_states(d2.main, c)) for c in d2.card_ids())
        assert total_states == 1142, total_states
        kc = ks = cond = missing = 0
        stack_links = {}
        for card in d2.card_ids():
            info = rivenlib.card_info(d2.main, card, names=names2)
            for h in info["hotspots"]:
                for lk in h["links"]:
                    if lk["kind"] == "card":
                        kc += 1
                        if lk["missing"]:
                            missing += 1
                    else:
                        ks += 1
                        stack_links[(card, lk["stack"], lk["global_card"])] = lk
                    if lk["conditions"]:
                        cond += 1
        assert (kc, ks, cond, missing) == (1671, 3, 3, 5), (kc, ks, cond, missing)
        assert stack_links[(455, "bspit", 122081)]["stack_id"] == 2
    finally:
        d2.close()

    with tempfile.TemporaryDirectory() as tmp:
        merged = os.path.join(tmp, "merged")
        only = [107, 112, 250, 437, 455]
        ok, skipped, _log = extract_riven.extract_multi([source, source2], merged,
                                                       only=only, quiet=True)
        assert (ok, skipped) == (10, 0), (ok, skipped)
        man = json.load(open(os.path.join(merged, "cards.json"), encoding="utf-8"))
        assert list(man["stacks"]) == ["bspit", "tspit"], list(man["stacks"])
        assert man["stacks"]["bspit"]["name"] == "Boiler Island"
        assert man["stacks"]["tspit"]["name"] == "Temple Island"
        cards = {(c["stack"], c["card"]): c for c in man["cards"]}
        assert len(cards) == 10

        def stack_links_of(c):
            return [lk for h in c["hotspots"] for lk in h["links"] if lk["kind"] == "stack"]

        l107 = stack_links_of(cards[("bspit", 107)])
        assert len(l107) == 1, l107
        assert l107[0]["stack"] == "tspit" and l107[0]["resolved"] is True
        assert l107[0]["target_card"] == 437, l107[0]
        l455 = stack_links_of(cards[("tspit", 455)])
        assert len(l455) == 1, l455
        assert l455[0]["stack"] == "bspit" and l455[0]["resolved"] is True
        assert l455[0]["target_card"] == 112, l455[0]
        # Garden Island is on a later disc, so this link stays unresolved
        l250 = stack_links_of(cards[("bspit", 250)])
        assert len(l250) == 1 and l250[0]["stack"] == "gspit", l250
        assert l250[0]["resolved"] is False and "target_card" not in l250[0], l250[0]

        b107 = cards[("bspit", 107)]
        assert b107["states"][0]["file"] == "bspit/card_107.png"
        t437 = cards[("tspit", 437)]
        assert t437["states"][0]["file"] == "tspit/card_437.png"
        for rel in ("bspit/card_107.png", "bspit/card_112.png", "tspit/card_437.png",
                    "tspit/card_455.png"):
            assert os.path.isfile(os.path.join(merged, *rel.split("/"))), rel
        w4, h4, rgb4 = read_png_rgb(os.path.join(merged, "tspit", "card_455.png"))
        assert (w4, h4) == (608, 392)
        assert hashlib.sha256(rgb4).hexdigest() == SAMPLE_HASHES_DISC2[455]


def check_disc3(source3):
    d = rivenlib.RivenDisc(source3)
    try:
        assert d.stack_id() == "jspit"
        assert sorted(a.name for a in d.main.archives) == ["J_DATA1.MHK", "J_DATA2.MHK"]
        cards = d.card_ids()
        assert len(cards) == 814 and 740 not in set(cards), (len(cards), 740 in set(cards))
        assert len(d.main.ids("tBMP")) == 1360
        names = rivenlib.load_name_lists(d.main)
        assert len(names["card"]) == 79 and len(names["stack"]) == 3
        assert rivenlib.card_info(d.main, 4, names=names)["card_name"] == "jtolagoonmide"
        assert sum(len(rivenlib.card_states(d.main, c)) for c in cards) == 1077
        for card, sha in SAMPLE_HASHES_DISC3.items():
            rgb, _info = rivenlib.compose_card(d.main, card)
            assert hashlib.sha256(rgb).hexdigest() == sha, (card, hashlib.sha256(rgb).hexdigest())
    finally:
        d.close()


def check_disc4(source4):
    d = rivenlib.RivenDisc(source4)
    try:
        assert d.stack_id() == "gspit"
        assert [a.name for a in d.main.archives] == ["G_DATA.MHK"]
        cards = d.card_ids()
        assert len(cards) == 267
        assert len(d.main.ids("tBMP")) == 439
        names = rivenlib.load_name_lists(d.main)
        assert rivenlib.card_info(d.main, 267, names=names)["card_name"] == "black"
        assert sum(len(rivenlib.card_states(d.main, c)) for c in cards) == 420
        for card, sha in SAMPLE_HASHES_DISC4.items():
            rgb, _info = rivenlib.compose_card(d.main, card)
            assert hashlib.sha256(rgb).hexdigest() == sha, (card, hashlib.sha256(rgb).hexdigest())
    finally:
        d.close()


def check_disc5(source5):
    # Disc 5 carries three independent stacks (O/P/R_DATA); --out extracts all.
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "all5")
        ok, skipped, _log = extract_riven.extract_multi([source5], out, only=[1], quiet=True)
        assert (ok, skipped) == (3, 0), (ok, skipped)
        man = json.load(open(os.path.join(out, "cards.json"), encoding="utf-8"))
        assert list(man["stacks"]) == ["ospit", "pspit", "rspit"], list(man["stacks"])
        for stack, sha in SAMPLE_HASHES_DISC5.items():
            path = os.path.join(out, stack, "card_001.png")
            assert os.path.isfile(path), path
            w, h, rgb = read_png_rgb(path)
            assert (w, h) == (608, 392)
            assert hashlib.sha256(rgb).hexdigest() == sha, (stack, hashlib.sha256(rgb).hexdigest())
    d = rivenlib.RivenDisc(source5)
    try:
        assert d.stack_id() == "ospit"
        assert len(d.card_ids()) == 89 and len(d.main.ids("tBMP")) == 218
    finally:
        d.close()


def check_all_discs(sources):
    """Merge all five discs (8 stacks) and resolve every cross-stack link."""
    only = [1, 4, 8, 30, 36, 54, 55, 107, 112, 155, 234, 235, 248, 250, 255,
            267, 389, 405, 406, 437, 455, 494, 610, 611, 812, 813]
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "all")
        res = run_riven.run_pipeline(sources, out, only=only)
        ok, skipped = res["extracted"], res["skipped"]
        assert skipped == 0, skipped
        assert (res["stacks"], res["cards"]) == (8, ok), res
        assert res["gallery"] and os.path.isfile(res["gallery"]), res
        gallery_html = open(res["gallery"], encoding="utf-8").read()
        assert "Riven card gallery" in gallery_html and '"target_card": 155' in gallery_html
        man = json.load(open(os.path.join(out, "cards.json"), encoding="utf-8"))
        assert list(man["stacks"]) == ALL_STACKS, list(man["stacks"])
        cards = {(c["stack"], c["card"]): c for c in man["cards"]}
        assert len(cards) == ok
        expected = [
            ("aspit", 1, "tspit", 155),
            ("bspit", 107, "tspit", 437),
            ("bspit", 250, "gspit", 36),
            ("bspit", 494, "jspit", 611),
            ("gspit", 30, "bspit", 248),
            ("gspit", 235, "jspit", 405),
            ("jspit", 406, "gspit", 234),
            ("jspit", 610, "bspit", 1),
            ("jspit", 813, "tspit", 54),
            ("tspit", 55, "jspit", 812),
            ("tspit", 389, "ospit", 1),
            ("tspit", 455, "bspit", 112),
        ]
        for src_stack, src_card, tgt_stack, tgt_card in expected:
            c = cards[(src_stack, src_card)]
            lks = [lk for h in c["hotspots"] for lk in h["links"] if lk["kind"] == "stack"]
            assert len(lks) == 1, (src_stack, src_card, lks)
            assert lks[0]["stack"] == tgt_stack and lks[0]["resolved"] is True, lks[0]
            assert lks[0]["target_card"] == tgt_card, (src_stack, src_card, lks[0])
            assert (tgt_stack, tgt_card) in cards, (tgt_stack, tgt_card)
        # split archives (J_DATA1+J_DATA2), patch layer (J_DATA3/B_DATA1) and startup
        assert cards[("jspit", 4)]["card_name"] == "jtolagoonmide"
        assert cards[("bspit", 8)]["card_name"] == "chipper"
        assert cards[("aspit", 1)]["states"][0]["file"] == "aspit/card_001.png"
        for stack, card, sha in [
            ("jspit", 4, SAMPLE_HASHES_DISC3[4]),
            ("jspit", 255, SAMPLE_HASHES_DISC3[255]),
            ("gspit", 267, SAMPLE_HASHES_DISC4[267]),
            ("pspit", 1, SAMPLE_HASHES_DISC5["pspit"]),
        ]:
            w, h, rgb = read_png_rgb(os.path.join(out, stack, "card_%03d.png" % card))
            assert (w, h) == (608, 392)
            assert hashlib.sha256(rgb).hexdigest() == sha, (stack, card, hashlib.sha256(rgb).hexdigest())


def main(argv):
    def arg_or_env(index, *envs):
        if len(argv) > index:
            return argv[index]
        for env in envs:
            value = os.environ.get(env)
            if value:
                return value
        return None

    source = arg_or_env(1, "RIVEN_ISO", "RIVEN_SOURCE")
    source2 = arg_or_env(2, "RIVEN_ISO2", "RIVEN_SOURCE2")
    source3 = arg_or_env(3, "RIVEN_ISO3", "RIVEN_SOURCE3")
    source4 = arg_or_env(4, "RIVEN_ISO4", "RIVEN_SOURCE4")
    source5 = arg_or_env(5, "RIVEN_ISO5", "RIVEN_SOURCE5")
    if not source:
        sys.exit("Riven disc image/folder not set: pass it as an argument or set RIVEN_ISO.")

    disc = rivenlib.RivenDisc(source)
    assert len(disc.card_ids()) == 498, len(disc.card_ids())
    assert len(disc.main.ids("tBMP")) == 819
    assert disc.extra is not None and len(disc.extra.ids("tBMP")) == 45
    info4 = rivenlib.card_info(disc.main, 4)
    assert info4["default_pictures"] == [1, 2], info4["default_pictures"]
    assert [p["tbmp"] for p in info4["pictures"]] == [816, 817]
    assert info4["pictures"][1]["rect"] == [88, 212, 276, 240]
    names = rivenlib.load_name_lists(disc.main)
    assert rivenlib.card_info(disc.main, 1)["hotspots"][0]["name_id"] == 0
    assert rivenlib.card_info(disc.main, 1, names=names)["hotspots"][0]["name"] == "left"
    assert rivenlib.card_info(disc.main, 8, names=names)["card_name"] == "chipper"
    assert disc.stack_id() == "bspit"
    for card, sha in SAMPLE_HASHES.items():
        rgb, _info = rivenlib.compose_card(disc.main, card)
        assert hashlib.sha256(rgb).hexdigest() == sha, (card, hashlib.sha256(rgb).hexdigest())
    disc.close()

    with tempfile.TemporaryDirectory() as tmp:
        ok, skipped, log_path = extract_riven.extract(source, tmp, quiet=True)
        assert (ok, skipped) == (498, 0), (ok, skipped)
        log = open(log_path, encoding="utf-8").read()
        assert "extracted 498 card backgrounds (0 skipped)" in log, log
        files = [f for f in os.listdir(tmp) if f.endswith(".png")]
        assert len(files) == 498, len(files)
        w, h, rgb = read_png_rgb(os.path.join(tmp, "card_004.png"))
        assert (w, h) == (608, 392), (w, h)
        assert hashlib.sha256(rgb).hexdigest() == SAMPLE_HASHES[4]
        manifest = json.load(open(os.path.join(tmp, "cards.json"), encoding="utf-8"))
        assert manifest["card_size"] == [608, 392]
        assert manifest["stack"] == "bspit" and manifest["stack_name"] == "Boiler Island"
        assert len(manifest["cards"]) == 498
        c4 = next(c for c in manifest["cards"] if c["card"] == 4)
        assert c4["default_pictures"] == [1, 2] and len(c4["pictures"]) == 2
        c8 = next(c for c in manifest["cards"] if c["card"] == 8)
        assert c8["card_name"] == "chipper", c8.get("card_name")
        c1 = next(c for c in manifest["cards"] if c["card"] == 1)
        assert [h["name"] for h in c1["hotspots"]] == ["left", "forward", "right"], c1["hotspots"]
        assert [h["links"][0]["target"] for h in c1["hotspots"]] == [2, 3, 4], c1["hotspots"]
        # navigation link graph: 1477 card links + 3 cross-stack links, 2 dangling targets
        kc = ks = cond = missing = cards_with_links = 0
        for c in manifest["cards"]:
            has = False
            for h in c["hotspots"]:
                for lk in h.get("links", []):
                    if lk["kind"] == "card":
                        kc += 1
                        if lk["missing"]:
                            missing += 1
                        else:
                            has = True
                        if lk["conditions"]:
                            cond += 1
                    else:
                        ks += 1
            if has:
                cards_with_links += 1
        assert (kc, ks, cond, missing, cards_with_links) == (1477, 3, 9, 1, 496), (
            kc, ks, cond, missing, cards_with_links)
        c107 = next(c for c in manifest["cards"] if c["card"] == 107)
        sl = [lk for h in c107["hotspots"] for lk in h["links"] if lk["kind"] == "stack"]
        assert sl == [{"kind": "stack", "stack_id": 0, "global_card": 84944, "conditions": [],
                       "script_type": 0, "script": "mouseDown", "stack": "tspit",
                       "resolved": False}], sl
        c465 = next(c for c in manifest["cards"] if c["card"] == 465)
        ml = [lk for h in c465["hotspots"] for lk in h["links"] if lk["kind"] == "card" and lk["missing"]]
        assert len(ml) == 1 and ml[0]["target"] == 466, ml
        assert manifest["states_extracted"] is False
        total_states = sum(len(c["states"]) for c in manifest["cards"])
        assert total_states == 809, total_states
        for c in manifest["cards"]:
            assert c["states"][0]["kind"] == "default"
            assert c["states"][0]["pictures"] == c["default_pictures"]
            assert c["states"][0]["file"] == "card_%03d.png" % c["card"]
            assert all(s["file"] is None for s in c["states"][1:])
        c284 = next(c for c in manifest["cards"] if c["card"] == 284)
        assert len(c284["states"]) == 24, len(c284["states"])
        # --only subset
        only_dir = os.path.join(tmp, "only")
        ok2, skipped2, _ = extract_riven.extract(source, only_dir, only=[1, 4], quiet=True)
        assert (ok2, skipped2) == (2, 0)
        assert sorted(f for f in os.listdir(only_dir) if f.endswith(".png")) == [
            "card_001.png", "card_004.png"]
        man2 = json.load(open(os.path.join(only_dir, "cards.json"), encoding="utf-8"))
        assert [c["card"] for c in man2["cards"]] == [1, 4]
        # alternate script-state export
        states_dir = os.path.join(tmp, "states")
        ok3, skipped3, _ = extract_riven.extract(source, states_dir, only=[4, 35, 284], quiet=True,
                                                  states=True)
        assert (ok3, skipped3) == (3, 0), (ok3, skipped3)
        man3 = json.load(open(os.path.join(states_dir, "cards.json"), encoding="utf-8"))
        assert man3["states_extracted"] is True
        c35 = next(c for c in man3["cards"] if c["card"] == 35)
        assert len(c35["states"]) == 6, len(c35["states"])
        files35 = sorted(s["file"] for s in c35["states"])
        assert files35 == ["card_035.png", "card_035_s2.png", "card_035_s3.png",
                           "card_035_s4.png", "card_035_s5.png", "card_035_s6.png"], files35
        c284s = next(c for c in man3["cards"] if c["card"] == 284)
        assert len(c284s["states"]) == 24 and c284s["states"][-1]["file"] == "card_284_s24.png"
        for fname in ("card_004.png", "card_004_s2.png", "card_035.png", "card_035_s6.png",
                      "card_284.png", "card_284_s24.png"):
            assert os.path.isfile(os.path.join(states_dir, fname)), fname
            w3, h3, _rows = read_png_rgb(os.path.join(states_dir, fname))
            assert (w3, h3) == (608, 392)
    notes = ["Disc 1: 498 cards, 819 tBMPs, 6 sample hashes matched"]
    if source2:
        check_disc2(source, source2)
        notes.append("Disc 2: 547 cards, 1157 tBMPs, merged cross-stack links resolved")
    if source3:
        check_disc3(source3)
        notes.append("Disc 3: 814 cards (J_DATA1+J_DATA2), 1077 states")
    if source4:
        check_disc4(source4)
        notes.append("Disc 4: 267 cards")
    if source5:
        check_disc5(source5)
        notes.append("Disc 5: ospit/pspit/rspit stacks")
    if source and source2 and source3 and source4 and source5:
        check_all_discs([source, source2, source3, source4, source5])
        notes.append("all 5 discs merged: 8 stacks, 12 cross-stack links resolved")
    print("test_extract OK (" + "; ".join(notes) + ")")


if __name__ == "__main__":
    main(sys.argv)
