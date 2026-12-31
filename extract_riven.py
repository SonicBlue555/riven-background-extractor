#!/usr/bin/env python3
"""Extract Riven: The Sequel to Myst (1997 PC) card backgrounds to PNG.

Usage:
    python extract_riven.py                  (no arguments: dialogs pick the source + output folder)
    python extract_riven.py <iso-or-folder>
    python extract_riven.py <iso-or-folder> <output_folder> [--only 1,4,35] [--states]
    python extract_riven.py <disc1> <disc2> [...] --out <output_folder> [--only 1,4,35] [--states]

<iso-or-folder> is a Riven disc image (.iso) or an extracted game folder with
DATA/B_DATA.MHK (Disc 1) or DATA/T_DATA.MHK (Disc 2), etc.  Every card whose
default load/enter script state (variables all zero) can be replayed is written
to <output_folder>/card_NNN.png at 608x392, plus cards.json (pictures,
hotspots, scripts metadata) and extract_log.txt.  --only takes comma-separated
card ids.  --states also writes alternate script-state variants as
card_NNN_sK.png (cards.json always lists every distinct state found).

With --out the output is merged across all supplied discs: every
<P>_DATA*.MHK stack archive is grouped by stack (e.g. a split Jungle stack
J_DATA1+J_DATA2+J_DATA3 patch, or Disc 5's O/P/R stacks on one disc), images go
to one <stack>/ subfolder each (bspit/card_001.png, tspit/card_001.png, ...), a
root cards.json has a 'stacks' map and cross-stack links resolved via each
stack's RMAP.  Run make_gallery.py on the merged folder for one combined
gallery, or use run_riven.py to extract and build the gallery in one step.
Single-disc mode without --out extracts that disc's primary stack
(largest prefix group).

Only Python 3 is needed (Tk for the dialogs comes with python.org installers).
No game data is included.
"""
import json
import os
import struct
import sys
import zlib

import rivenlib

TITLE = "Riven Background Extractor"


def write_png(path, w, h, rgb):
    """Write top-first RGB bytes as an 8-bit opaque RGB PNG."""
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(bytes(raw), 6)))
        f.write(chunk(b"IEND", b""))


def _join_rel(prefix, name):
    return prefix + "/" + name if prefix else name


def _extract_stack(archive, cards, out_dir, prefix, names, states, quiet, log,
                   progress=None, progress_total=0):
    """Extract `cards` from one archive into out_dir[/prefix]; returns (manifest, ok, skipped)."""
    if prefix:
        os.makedirs(os.path.join(out_dir, prefix), exist_ok=True)
    manifest = []
    ok = skipped = 0
    for i, card in enumerate(cards, start=1):
        where = ("%s card %03d" % (prefix, card)) if prefix else ("card %03d" % card)
        try:
            rgb, info = rivenlib.compose_card(archive, card, names=names)
            base_png = "card_%03d.png" % card
            write_png(os.path.join(out_dir, prefix, base_png),
                      rivenlib.CARD_W, rivenlib.CARD_H, rgb)
            info["states"] = []
            for si, st in enumerate(rivenlib.card_states(archive, card)):
                entry = {"name": "default" if si == 0 else "alt_%d" % (si + 1),
                         "kind": "default" if si == 0 else "alternate",
                         "variables": st["variables"],
                         "pictures": st["pictures"],
                         "file": _join_rel(prefix, base_png) if si == 0 else None}
                info["states"].append(entry)
            if states:
                for si, entry in enumerate(info["states"][1:], start=2):
                    fname = "card_%03d_s%d.png" % (card, si)
                    try:
                        alt_rgb = rivenlib.compose_pictures(archive, info["pictures"],
                                                            entry["pictures"])
                        write_png(os.path.join(out_dir, prefix, fname),
                                  rivenlib.CARD_W, rivenlib.CARD_H, alt_rgb)
                        entry["file"] = _join_rel(prefix, fname)
                    except Exception as e:
                        line = "%s state %d skipped: %s" % (where, si, e)
                        log.append(line)
                        if not quiet:
                            print(line)
            manifest.append(info)
            ok += 1
        except Exception as e:
            skipped += 1
            line = "%s skipped: %s" % (where, e)
            log.append(line)
            if not quiet:
                print(line)
        if progress is not None:
            progress(i, progress_total or len(cards), where)
    return manifest, ok, skipped


def extract(source, out_dir, only=None, progress=None, quiet=False, states=False):
    """Extract Riven cards from `source` to `out_dir`.

    Writes card_NNN.png (+ card_NNN_sK.png when states=True), cards.json and
    extract_log.txt.  Returns (extracted, skipped, log_path).
    """
    disc = rivenlib.RivenDisc(source)
    try:
        os.makedirs(out_dir, exist_ok=True)
        names = rivenlib.load_name_lists(disc.main)
        stack = disc.stack_id()
        cards = disc.card_ids()
        if only:
            wanted = set(only)
            cards = [c for c in cards if c in wanted]
        log = []
        manifest, ok, skipped = _extract_stack(
            disc.main, cards, out_dir, "", names, states, quiet, log,
            progress=progress, progress_total=len(cards))
    finally:
        disc.close()
    summary = "extracted %d card backgrounds (%d skipped) -> %s" % (ok, skipped, out_dir)
    log.append(summary)
    with open(os.path.join(out_dir, "cards.json"), "w", encoding="utf-8") as f:
        json.dump({"game": "Riven: The Sequel to Myst", "card_size": [rivenlib.CARD_W, rivenlib.CARD_H],
                   "stack": stack,
                   "stack_name": rivenlib.STACK_INFO.get(stack, ("", ""))[0],
                   "states_extracted": bool(states),
                   "names": names,
                   "cards": manifest}, f, indent=1)
    log_path = os.path.join(out_dir, "extract_log.txt")
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
    return ok, skipped, log_path


def extract_multi(sources, out_dir, only=None, quiet=False, states=False, progress=None):
    """Extract every stack from one or more Riven discs into one merged folder.

    All <P>_DATA*.MHK files across the sources are grouped by stack prefix and
    layered in priority order (higher data number / 1.02 patch first, matching
    the game's Data3 > Data2 > Data1 order).  Images go to
    <out_dir>/<stack>/card_NNN.png (+ card_NNN_sK.png with states=True).  Root
    cards.json has a 'stacks' map (name + NAME lists per extracted stack) and
    cards with 'stack'; changeStack links whose target stack and global card id
    are loaded are marked resolved=True with target_card set.
    progress, when given, is called as progress(done, total, what) per card.
    Returns (extracted, skipped, log_path).
    """
    if not sources:
        raise ValueError("no disc sources given")
    by_stack = {}
    seen = {}
    for source in sources:
        src = rivenlib.RivenSource(source)
        try:
            files = src.stack_archives()
            path = src.path
        finally:
            src.close()
        if not files:
            raise ValueError("%s has no DATA/?_DATA.MHK stack archive" % path)
        for prefix, num, relpath, _size in files:
            stack = rivenlib.stack_id_from_prefix(prefix)
            if not stack:
                raise ValueError("unknown stack archive %s in %s" % (relpath, path))
            key = (stack, num)
            if key in seen:
                raise ValueError("duplicate stack %s archive %s in %s and %s" % (
                    stack, relpath.split("/")[-1], seen[key], path))
            seen[key] = path
            by_stack.setdefault(stack, []).append((num, relpath, source))
    os.makedirs(out_dir, exist_ok=True)
    wanted = set(only) if only else None
    log = []
    cards_out = []
    stacks = {}
    rmaps = {}
    stack_cards = {}
    ok_total = skipped_total = 0
    for stack in sorted(by_stack):
        # group this stack's archives by source so each ISO/folder is opened once
        per_source = {}
        for num, relpath, source in by_stack[stack]:
            per_source.setdefault(source, []).append((num, relpath))
        loaded = []
        for source, items in per_source.items():
            src = rivenlib.RivenSource(source)
            try:
                for num, relpath in items:
                    loaded.append((num, rivenlib.MhkArchive(
                        src.read(relpath), relpath.split("/")[-1])))
            finally:
                src.close()
        loaded.sort(key=lambda item: -item[0])
        layer = rivenlib.StackArchive([arc for _num, arc in loaded])
        names = rivenlib.load_name_lists(layer)
        all_cards = sorted(set(layer.ids("CARD")) & set(layer.ids("PLST")))
        stack_cards[stack] = set(all_cards)
        rmaps[stack] = rivenlib.parse_rmap(layer)
        cards = [c for c in all_cards if c in wanted] if wanted else all_cards
        manifest, ok, skipped = _extract_stack(
            layer, cards, out_dir, stack, names, states, quiet, log, progress=progress)
        del layer, loaded
        if manifest:
            for info in manifest:
                info["stack"] = stack
            cards_out.extend(manifest)
            stacks[stack] = {"name": rivenlib.STACK_INFO.get(stack, ("", ""))[0], "names": names}
        ok_total += ok
        skipped_total += skipped
    for info in cards_out:
        for h in info["hotspots"]:
            for lk in h["links"]:
                if lk["kind"] != "stack":
                    continue
                target_stack = lk.get("stack", "")
                rmap = rmaps.get(target_stack)
                if rmap and lk["global_card"] in rmap:
                    local = rmap.index(lk["global_card"])
                    if local in stack_cards[target_stack]:
                        lk["resolved"] = True
                        lk["target_card"] = local
    summary = "extracted %d card backgrounds (%d skipped) -> %s" % (
        ok_total, skipped_total, out_dir)
    log.append(summary)
    with open(os.path.join(out_dir, "cards.json"), "w", encoding="utf-8") as f:
        json.dump({"game": "Riven: The Sequel to Myst",
                   "card_size": [rivenlib.CARD_W, rivenlib.CARD_H],
                   "states_extracted": bool(states),
                   "stacks": stacks,
                   "cards": cards_out}, f, indent=1)
    log_path = os.path.join(out_dir, "extract_log.txt")
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
    return ok_total, skipped_total, log_path


def _ask_paths():
    import tkinter as tk
    from tkinter import filedialog, ttk
    root = tk.Tk()
    root.title(TITLE)
    root.resizable(False, False)
    choice = {"src": None}
    ttk.Label(root, text="Select your Riven: The Sequel to Myst (1997 PC) data:",
              padding=(14, 10, 14, 6)).pack()
    row = ttk.Frame(root, padding=(14, 0, 14, 12))
    row.pack()

    def pick_image():
        p = filedialog.askopenfilename(parent=root, title="Select a Riven disc image (.iso)",
                                       filetypes=[("Riven disc image", "*.iso"), ("All files", "*.*")])
        if p:
            choice["src"] = p
            root.quit()

    def pick_folder():
        p = filedialog.askdirectory(parent=root, title="Select the extracted Riven disc folder (with DATA/?_DATA.MHK)")
        if p:
            choice["src"] = p
            root.quit()

    ttk.Button(row, text="Disc image...", command=pick_image).pack(side="left", padx=4)
    ttk.Button(row, text="Game folder...", command=pick_folder).pack(side="left", padx=4)
    ttk.Button(row, text="Cancel", command=root.quit).pack(side="left", padx=4)
    root.mainloop()
    src = choice["src"]
    if not src:
        root.destroy()
        return None, None
    out = filedialog.askdirectory(parent=root, title="Select the output folder for the card backgrounds")
    root.destroy()
    return src, out or None


def _message(text, error=False):
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        try:
            (messagebox.showerror if error else messagebox.showinfo)(TITLE, text)
        finally:
            root.destroy()
    except Exception:
        print(text)


def _progress_ui():
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title(TITLE)
    root.resizable(False, False)
    label = ttk.Label(root, text="Extracting...", padding=(14, 10))
    label.pack()
    bar = ttk.Progressbar(root, maximum=1, length=380, mode="determinate")
    bar.pack(padx=14, pady=(0, 14))

    def progress(done, total, what):
        bar["maximum"] = max(total, 1)
        bar["value"] = done
        label.config(text="Extracting %d / %d  (%s)" % (done, total, what))
        try:
            root.update()
        except Exception:
            pass

    return root, progress


def main(argv):
    args, only, states, out = [], None, False, None
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            print(__doc__)
            return 0
        if a == "--only" and i + 1 < len(argv):
            only = [int(x) for x in argv[i + 1].split(",") if x]
            i += 2
            continue
        if a == "--out" and i + 1 < len(argv):
            out = argv[i + 1]
            i += 2
            continue
        if a.startswith("--only="):
            only = [int(x) for x in a.split("=", 1)[1].split(",") if x]
        elif a.startswith("--out="):
            out = a.split("=", 1)[1]
        elif a == "--states":
            states = True
        elif a.startswith("--"):
            print("Unknown option: %s" % a)
            print(__doc__)
            return 1
        else:
            args.append(a)
        i += 1
    if out is not None:
        if not args:
            print(__doc__)
            return 1
        try:
            ok, skipped, _log_path = extract_multi(args, out, only=only, states=states)
        except Exception as e:
            print("Error: %s" % e)
            return 1
        print("extracted %d card backgrounds (%d skipped) -> %s" % (ok, skipped, out))
        return 0
    gui = False
    if not args:
        if len(argv) > 1:
            print(__doc__)
            return 1
        try:
            source, out_dir = _ask_paths()
        except Exception as e:
            print("Cannot open dialogs (%s); pass <iso-or-folder> [<output_folder>]." % e)
            print(__doc__)
            return 1
        if not source or not out_dir:
            return 0
        gui = True
    elif len(args) == 1:
        source = args[0]
        base = os.path.abspath(source)
        out_dir = os.path.join(base if os.path.isdir(base) else os.path.dirname(base), "backgrounds")
        gui = True
    elif len(args) == 2:
        source, out_dir = args[0], args[1]
    else:
        print(__doc__)
        return 1
    if gui:
        try:
            root, progress = _progress_ui()
        except Exception:
            root, progress = None, None
        try:
            ok, skipped, log_path = extract(source, out_dir, only, progress=progress, quiet=True,
                                            states=states)
        except Exception as e:
            if root is not None:
                root.destroy()
            _message("Extraction failed:\n%s" % e, error=True)
            return 1
        if root is not None:
            root.destroy()
        _message("Extracted %d card backgrounds (%d skipped)\nLog: %s" % (ok, skipped, log_path))
        return 0
    try:
        ok, skipped, log_path = extract(source, out_dir, only, states=states)
    except Exception as e:
        print("Error: %s" % e)
        return 1
    print("extracted %d card backgrounds (%d skipped) -> %s" % (ok, skipped, out_dir))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
