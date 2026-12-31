#!/usr/bin/env python3
"""One-step launcher for the Riven: The Sequel to Myst (1997 PC) extractor.

Usage:
    python run_riven.py                                  # dialogs: add discs/folders, pick output
    python run_riven.py --gui [--only 1,4] [--states]    # force dialogs
    python run_riven.py <iso-or-folder>                  # -> backgrounds/ next to the source
    python run_riven.py <iso-or-folder> <output_folder> [--only 1,4] [--states] [--no-gallery]
    python run_riven.py <disc1> <disc2> ... --out <output_folder> [--only 1,4] [--states] [--no-gallery]

Runs both steps automatically:
  1. extract_riven.extract_multi() - extract every stack into one merged output
     (stack subfolders, cards.json, extract_log.txt)
  2. make_gallery.build_gallery() - write gallery.html beside the PNGs

All stacks from the supplied discs/folders are merged even for a single source,
so the gallery includes every stack on that disc (e.g. bspit/aspit on Disc 1,
ospit/pspit/rspit on Disc 5).  Only Python 3 is needed (Tk for the dialogs comes
with python.org installers).
"""
import json
import os
import sys
import time
import webbrowser

import extract_riven

TITLE = "Riven Background Extractor"


def run_pipeline(sources, out_dir, only=None, states=False, progress=None, make_gallery=True):
    """Extract all stacks from `sources` then build gallery.html.

    sources may be a single disc image/folder or a list of them.  progress,
    when given, is called as progress(phase, done, total, text).  Returns a
    summary dict.
    """
    if isinstance(sources, (str, os.PathLike)):
        sources = [sources]
    sources = [os.path.abspath(os.fspath(s)) for s in sources]
    if not sources:
        raise ValueError("no Riven disc image or game folder given")
    out_dir = os.path.abspath(out_dir)

    def report(phase, done, total, text):
        if progress is not None:
            try:
                progress(phase, done, total, text)
            except Exception:
                pass

    def on_extract(done, total, what):
        report("extract", done, total, what)

    report("extract", 0, 0, "scanning disc images and archives...")
    t0 = time.time()
    ok, skipped, log_path = extract_riven.extract_multi(
        sources, out_dir, only=only, quiet=True, states=states, progress=on_extract)
    with open(os.path.join(out_dir, "cards.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    cards = manifest.get("cards", [])
    links = [lk for c in cards for h in c.get("hotspots", []) for lk in h.get("links", [])]
    resolved = sum(1 for lk in links
                   if (lk.get("kind") == "stack" and lk.get("resolved"))
                   or (lk.get("kind") == "card" and not lk.get("missing")))
    gallery_path = None
    gallery_error = None
    if make_gallery:
        report("gallery", 0, 0, "building gallery.html...")
        try:
            import make_gallery as gallery
            gallery_path = gallery.build_gallery(out_dir)
        except Exception as e:
            gallery_error = str(e)
    return {
        "extracted": ok,
        "skipped": skipped,
        "log": log_path,
        "stacks": len(manifest.get("stacks", {})),
        "cards": len(cards),
        "links": len(links),
        "resolved_links": resolved,
        "gallery": gallery_path,
        "gallery_error": gallery_error,
        "out_dir": out_dir,
        "seconds": round(time.time() - t0, 1),
    }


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


def _ask_yes_no(title, text):
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        try:
            return bool(messagebox.askyesno(title, text))
        finally:
            root.destroy()
    except Exception:
        return True


def _ask_sources():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title(TITLE)
    root.resizable(False, False)
    root.protocol("WM_DELETE_WINDOW", root.quit)
    sources = []
    result = {"ok": False}
    ttk.Label(
        root,
        text="Add Riven: The Sequel to Myst (1997 PC) disc images (.iso) or extracted game folders.\n"
             "Add several discs to merge every stack into one gallery.",
        padding=(14, 10, 14, 4), justify="left").pack(anchor="w")
    box = ttk.Frame(root, padding=(14, 6, 14, 6))
    box.pack(fill="both", expand=True)
    lb = tk.Listbox(box, height=7, width=88, selectmode=tk.EXTENDED, activestyle="none")
    lb.pack(side="left", fill="both", expand=True)
    sb = ttk.Scrollbar(box, orient="vertical", command=lb.yview)
    sb.pack(side="right", fill="y")
    lb.config(yscrollcommand=sb.set)

    def add_paths(paths):
        if isinstance(paths, str):
            paths = [paths]
        for p in paths:
            if not p:
                continue
            ap = os.path.abspath(p)
            if any(os.path.normcase(ap) == os.path.normcase(s) for s in sources):
                continue
            sources.append(ap)
            lb.insert(tk.END, ap)

    def pick_images():
        paths = filedialog.askopenfilenames(
            parent=root, title="Select Riven disc image(s)",
            filetypes=[("Riven disc image", "*.iso"), ("All files", "*.*")])
        add_paths(paths)

    def pick_folder():
        p = filedialog.askdirectory(
            parent=root, title="Select an extracted Riven disc folder (with DATA/?_DATA.MHK)")
        if p:
            add_paths([p])

    def remove_selected():
        for idx in reversed(lb.curselection()):
            del sources[idx]
            lb.delete(idx)

    def proceed():
        if not sources:
            messagebox.showwarning(
                TITLE, "Add at least one Riven disc image or game folder first.", parent=root)
            return
        result["ok"] = True
        root.quit()

    btns = ttk.Frame(root, padding=(14, 0, 14, 8))
    btns.pack(fill="x")
    ttk.Button(btns, text="Add disc image(s)...", command=pick_images).pack(side="left", padx=(0, 4))
    ttk.Button(btns, text="Add game folder...", command=pick_folder).pack(side="left", padx=4)
    ttk.Button(btns, text="Remove selected", command=remove_selected).pack(side="left", padx=4)
    nav = ttk.Frame(root, padding=(14, 0, 14, 12))
    nav.pack(fill="x")
    ttk.Button(nav, text="Continue", command=proceed).pack(side="right")
    ttk.Button(nav, text="Cancel", command=root.quit).pack(side="right", padx=(0, 4))
    root.bind("<Return>", lambda e: proceed())
    root.bind("<Escape>", lambda e: root.quit())
    root.mainloop()
    if not result["ok"]:
        root.destroy()
        return None, None
    root.withdraw()
    out = filedialog.askdirectory(
        parent=root, title="Select the output folder for card backgrounds and gallery")
    root.destroy()
    if not out:
        return None, None
    return sources, out


def _progress_ui():
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title(TITLE)
    root.resizable(False, False)
    label = ttk.Label(root, text="Starting...", padding=(14, 10))
    label.pack()
    bar = ttk.Progressbar(root, maximum=1, length=440, mode="determinate")
    bar.pack(padx=14, pady=(0, 14))

    def progress(phase, done, total, text):
        if phase == "extract" and total:
            bar["maximum"] = max(total, 1)
            bar["value"] = done
            label.config(text="Extracting Riven cards: %d / %d  (%s)" % (done, total, text))
        elif phase == "extract":
            label.config(text="Extracting Riven cards...")
        elif phase == "gallery":
            bar["value"] = bar["maximum"]
            label.config(text="Building gallery.html...")
        try:
            root.update()
        except Exception:
            pass

    return root, progress


def _run_gui(only=None, states=False, no_gallery=False):
    sources, out_dir = _ask_sources()
    if not sources or not out_dir:
        return 0
    try:
        root, progress = _progress_ui()
    except Exception:
        root, progress = None, None
    try:
        res = run_pipeline(sources, out_dir, only=only, states=states, progress=progress,
                           make_gallery=not no_gallery)
    except Exception as e:
        if root is not None:
            try:
                root.destroy()
            except Exception:
                pass
        _message("Extraction failed:\n%s" % e, error=True)
        return 1
    if root is not None:
        try:
            root.destroy()
        except Exception:
            pass
    lines = [
        "Extracted %d card backgrounds (%d skipped)" % (res["extracted"], res["skipped"]),
        "Stacks: %d  -  Cards: %d  -  Links: %d (%d resolved)" % (
            res["stacks"], res["cards"], res["links"], res["resolved_links"]),
        "Output: %s" % res["out_dir"],
        "Elapsed: %.1f s" % res["seconds"],
    ]
    if res["gallery"]:
        lines.append("Gallery: %s" % res["gallery"])
    elif res["gallery_error"]:
        lines.append("Gallery not built: %s" % res["gallery_error"])
    _message("\n".join(lines))
    if res["gallery"]:
        if _ask_yes_no("Open gallery", "Open the gallery now in your browser?"):
            try:
                from pathlib import Path
                webbrowser.open(Path(res["gallery"]).resolve().as_uri())
            except Exception:
                pass
    return 0


def main(argv):
    args = []
    only = None
    states = False
    out = None
    force_gui = False
    no_gallery = False
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            print(__doc__)
            return 0
        if a == "--gui":
            force_gui = True
        elif a == "--no-gallery":
            no_gallery = True
        elif a == "--states":
            states = True
        elif a == "--out" or a.startswith("--out="):
            if a == "--out":
                if i + 1 >= len(argv):
                    print("--out needs an output folder")
                    return 1
                out = argv[i + 1]
                i += 2
                continue
            out = a.split("=", 1)[1]
        elif a == "--only" or a.startswith("--only="):
            if a == "--only":
                if i + 1 >= len(argv):
                    print("--only needs comma-separated card ids")
                    return 1
                raw = argv[i + 1]
                i += 2
            else:
                raw = a.split("=", 1)[1]
                i += 1
            try:
                only = [int(x) for x in raw.split(",") if x]
            except ValueError:
                print("Invalid --only value: %s" % raw)
                return 1
            if not only:
                print("--only needs at least one card id")
                return 1
            continue
        elif a.startswith("--"):
            print("Unknown option: %s" % a)
            print(__doc__)
            return 1
        else:
            args.append(a)
        i += 1
    if out is not None and not out:
        print("--out needs an output folder")
        return 1
    if force_gui or (not args and out is None):
        if args or out is not None:
            print(__doc__)
            return 1
        try:
            return _run_gui(only=only, states=states, no_gallery=no_gallery)
        except Exception as e:
            print("Cannot open dialogs (%s); pass a disc image or folder." % e)
            print(__doc__)
            return 1
    if out is not None:
        if not args:
            print(__doc__)
            return 1
        sources = args
        out_dir = out
    elif len(args) == 1:
        base = os.path.abspath(args[0])
        out_dir = os.path.join(base if os.path.isdir(base) else os.path.dirname(base), "backgrounds")
        sources = args
    elif len(args) == 2:
        sources = [args[0]]
        out_dir = args[1]
    else:
        print(__doc__)
        return 1
    try:
        res = run_pipeline(sources, out_dir, only=only, states=states,
                           make_gallery=not no_gallery)
    except Exception as e:
        print("Error: %s" % e)
        return 1
    print("extracted %d card backgrounds (%d skipped) -> %s" % (
        res["extracted"], res["skipped"], res["out_dir"]))
    print("stacks %d, cards %d, links %d (%d resolved)" % (
        res["stacks"], res["cards"], res["links"], res["resolved_links"]))
    if res["gallery"]:
        print("gallery:", res["gallery"])
    elif res["gallery_error"]:
        print("gallery not built:", res["gallery_error"])
    print("elapsed %.1f s" % res["seconds"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
