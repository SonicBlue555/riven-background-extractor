# Riven: The Sequel to Myst (PC) Background Extractor

Extractor for the pre-rendered card backgrounds of **Riven: The Sequel to Myst**
(1997 PC release by Cyan / Red Orb), reading the original Mohawk (`.MHK`)
archives straight from a disc image or an extracted game folder.

No game data is included: you need your own copy of the original 1997 Riven to
use the extractor. (The 2024 Riven remake is real-time 3D and is not supported.)

Current status: **Discs 1-5, all eight stacks** are implemented and tested on
the original English 1997 CD release (v1.02, discs `RIVEN1.ISO` ... `Riven5.iso`):
`aspit` startup (8 cards), `bspit` Boiler Island (498), `tspit` Temple Island
(547), `jspit` Jungle Island (814), `gspit` Garden Island (267), `ospit`
Survey Island (89), `pspit` Prison Island (47), `rspit` Riven (37).

## Features

- **Source** - a Riven disc image (`.iso`) or an extracted game folder. All CD
  layouts are handled automatically: `DATA/B_DATA.MHK` (Disc 1) plus
  `B2_DATA.MHK` extra bitmaps and `ALL/A_DATA.MHK` startup cards, split Jungle
  archives `J_DATA1.MHK` + `J_DATA2.MHK` (Disc 3), three independent stacks on
  Disc 5 (`O_DATA`, `P_DATA`, `R_DATA`), and 1.02 patch archives (`B_DATA1.MHK`,
  `J_DATA3.MHK`, found in `ALL/`) layered over the base stack in the game's
  Data3 > Data2 > Data1 priority order. The Mohawk archives are parsed in
  memory; nothing is written back to the game data. Several discs can be merged
  into one output (`--out`, see below).
- **Cards** - each card's `CARD` load/enter scripts are replayed with all
  variables at 0 to find the `activatePLST` calls for the default state
  (falling back to picture 1 like the game's default load script). The selected
  `PLST` pictures are drawn opaque at their rectangles on the 608x392 screen
  and written to `card_NNN.png`. Cards with alternate variable states or
  overlays keep all layer records in the manifest.
- **Images** - `tBMP` decoding: Riven's custom 8-bit compressed format
  (`0x040a`, BGR palette) plus uncompressed 8-bit (`0x000a`) and uncompressed
  24-bit BGR (`0x0004`). Across the eight stacks there are 4,186 `tBMP`
  records, 4,144 referenced by `PLST` pictures; the full five-disc extraction
  renders every card state without decode errors. 24-bit support covers the
  extra `B2_DATA.MHK` bitmaps (ids 50000-50046, not referenced by any card).
- **Manifest** - `cards.json` lists for every extracted card: `card`,
  `name_id`, `card_name` (Riven's internal debug name when present),
  `zip_mode`, `pictures` (`index`, `tbmp`, `rect`), the `default_pictures`
  indices, and `hotspots` (`blst_id`, `name_id`, `name`, `rect`, `cursor`,
  `index`, `transition`, `flags`). The archive's stack (`bspit` = Boiler
  Island on Disc 1) and `NAME` lists are included at the top. `extract_log.txt`
  records skipped cards and the summary. In merged multi-disc output, the root
  `cards.json` has a `stacks` map (`stack -> {name, names}`: stack name and its
  `NAME` lists), each card carries its `stack`, and image paths are relative to
  the output root (e.g. `bspit/card_001.png`).
- **Alternate states** - `cards.json` always lists every distinct PLST
  selection reachable from the card's load/enter script switches (default state
  first, with the non-zero variable assignments). Across all five discs this
  is 3,770 states for 2,307 cards (Disc 1 alone: 809 states for 498 cards).
  Passing `--states` also renders the non-default states as `card_NNN_sK.png`
  (1,463 extra PNGs across all discs).
- **Hotspot links** - each hotspot's scripts are parsed for `changeCard`
  (card -> card navigation) and `changeStack` (cross-island links with global
  card ids) commands, including commands inside switch branches (conditions
  are recorded). Every hotspot gets a `links` list in `cards.json`:
  `{kind: "card", target, missing, self, script, conditions}` or
  `{kind: "stack", stack, global_card, resolved, ...}`. Across all five discs
  there are 6,953 card links, 12 cross-stack `changeStack` links, 30
  conditional links and 8 links to cards absent from the data (`bspit` 465 ->
  missing 466; `jspit` 739 -> missing 740 twice; five on `tspit`). In merged
  output, `changeStack` links are resolved through the target stack's `RMAP`
  table and get `resolved: true` plus the local `target_card`; with all eight
  stacks loaded **all 12 cross-stack links resolve** (e.g. `aspit` 1 -> `tspit`
  155, `bspit` 107 -> `tspit` 437, `gspit` 30 -> `bspit` 248, `jspit` 813 ->
  `tspit` 54, `tspit` 389 -> `ospit` 1). Links whose target stack is not loaded
  stay `resolved: false`.
- **HTML gallery** - `python make_gallery.py <extract_dir>` writes an
  interactive `gallery.html` beside the PNGs: searchable/filterable thumbnail
  grid, card detail view with state selector buttons (Default / Alt 2 ...),
  layers, PLST rectangles, hotspot list and an on-image hotspot rectangle
  overlay, plus arrow-key navigation. Hotspots with card links are clickable
  (green box -> target card) with a Back button that works across stacks;
  unresolved/missing links are shown as disabled chips. Merged galleries add a
  stack filter, stack badges on thumbnails, and per-stack variable names. It is
  self-contained (no server or network) and lazy-loads thumbnails.
- **One-step launcher** - `run_riven.py` and the
  `Extract Riven Backgrounds.bat/.command/.sh` launchers pick one or more Riven
  disc images/extracted game folders and an output folder, extract every stack
  into one merged output, build `gallery.html` automatically, show progress and
  a summary, then optionally open the gallery in the browser. Only Python 3 is
  needed (no Pillow). The command line does the same and keeps `--only 1,4,35`,
  `--states` and `--no-gallery`.

All-discs tested results (v1.02 English CDs, Python 3.12):

| Disc | Stack | Cards | States | Notes |
|------|-------|------:|-------:|-------|
| 1 | `aspit` startup | 8 | 9 | from `ALL/A_DATA.MHK` |
| 1 | `bspit` Boiler Island | 498 | 809 | `B_DATA.MHK` + `B_DATA1.MHK` patch; 43 of 810 PLST pictures unselected |
| 2 | `tspit` Temple Island | 547 | 1,142 | `T_DATA.MHK` |
| 3 | `jspit` Jungle Island | 814 | 1,077 | split `J_DATA1.MHK` + `J_DATA2.MHK` (+ `J_DATA3.MHK` patch from Disc 1); card 740 absent |
| 4 | `gspit` Garden Island | 267 | 420 | `G_DATA.MHK` |
| 5 | `ospit` Survey Island | 89 | 203 | `O_DATA.MHK` |
| 5 | `pspit` Prison Island | 47 | 60 | `P_DATA.MHK` |
| 5 | `rspit` Riven | 37 | 50 | `R_DATA.MHK`; card 36 script references a missing PLST index 3 (only PLST 1 exists) |

Merged all-discs run:
`extract_riven.py RIVEN1.ISO Riven2.iso Riven3.iso Riven4.iso Riven5.iso --out <out> --states`
produced **2,307 cards (0 skipped)** and **3,770 PNGs** (2,307 defaults + 1,463
alternates) in ~526 s, with one merged `cards.json`. All 12 cross-stack links
resolved. The merged gallery was checked in the browser: 8-stack filter, stack
badges, states/variable names, cross-stack hotspot/card clicks and Back history
across stacks.

Disc 1 alone: 498 cards in ~68 s (~142 s with `--states`, 809 PNGs), 819
`tBMP`s, 1,781 hotspots, 450 cards with a single default picture and 48 with
overlays. Merged Discs 1+2: 1,045 cards / 1,951 PNGs in ~403 s, with 2 of 6
cross-stack links resolved (the other 4 wanted Discs 3-5).

## Installation / Usage

Only Python 3 is needed for both steps (Tk comes with python.org installers for
the dialogs). No Pillow or other dependency is required.

Recommended one-step flow:

```
python run_riven.py                              # dialogs: add discs/folders -> backgrounds + gallery
python run_riven.py <Riven-Disc1.iso>            # -> backgrounds/ next to the ISO + gallery
python run_riven.py <Riven-Disc1.iso> <out> [--only 1,4] [--states] [--no-gallery]
python run_riven.py <disc1> ... <disc5> --out <out> [--only 1,4] [--states] [--no-gallery]
```

On Windows/macOS/Linux, double-click `Extract Riven Backgrounds.bat` /
`.command` (or run `.sh`) to use the Tk dialogs: add one or more disc
images/folders, choose an output folder, and the launcher extracts every stack,
builds `gallery.html`, shows a summary, and offers to open the gallery.
`run_riven.py` always uses the merged multi-stack layout (stack subfolders plus
a root `cards.json`/`gallery.html`), even for a single disc, so every stack on
that disc is included (Disc 1's `bspit`+`aspit`, Disc 5's
`ospit`+`pspit`+`rspit`). `--only`, `--states` and `--no-gallery` work on the
command line; the interactive dialogs don't expose them.

Separate steps (same extraction, more control):

```
python extract_riven.py                          # dialogs
python extract_riven.py <Riven-Disc1.iso>        # -> backgrounds/ next to the ISO
python extract_riven.py <Riven-Disc1.iso> <out> [--only 1,4] [--states]
python extract_riven.py <disc1> <disc2> ... <disc5> --out <out> [--only 1,4] [--states]
python make_gallery.py <out>                     # -> <out>/gallery.html
```

Single-disc output from `extract_riven.py` is `card_001.png` ...
`card_NNN.png` at 608x392 (plus `card_NNN_sK.png` for alternate states with
`--states`), `cards.json`, `extract_log.txt` and (after `make_gallery.py`)
`gallery.html`. Without `--out` a single disc yields its primary stack (largest
prefix group): Disc 1 `bspit`, Disc 2 `tspit`, Disc 3 `jspit`, Disc 4 `gspit`,
Disc 5 `ospit` (use `--out` or `run_riven.py` for Disc 5's `pspit`/`rspit` and
Disc 1's `aspit` startup stack).

Merged output (`--out`, or any `run_riven.py` run) combines every stack archive
found across the supplied discs or folders: `aspit/card_001.png`,
`bspit/card_001.png`, `tspit/card_001.png`, ... (one subfolder per stack, same
`card_NNN_sK.png` alternates with `--states`), a merged root `cards.json`,
`extract_log.txt` and `gallery.html`. Splits and patches across discs are
layered automatically (e.g. Disc 1's `J_DATA3.MHK` over Disc 3's
`J_DATA2.MHK`+`J_DATA1.MHK`). `--only` applies to card ids in every stack;
duplicate stack archives are rejected.

## Tests

```
python test_rivenlib.py                 # synthetic tests (no game data): formats, states, links, merged/layered/multi-stack layouts, one-step pipeline/CLI
python test_extract.py <disc1> [<disc2> ... <disc5>]  # real discs: metadata, hashes, merged link resolution
```

`test_extract.py` also accepts `RIVEN_ISO` / `RIVEN_SOURCE` (Disc 1) and
`RIVEN_ISO2`..`RIVEN_ISO5` / `RIVEN_SOURCE2`..`RIVEN_SOURCE5` (Discs 2-5)
environment variables instead of CLI arguments. With all five discs it checks
the full 8-stack merged extraction and all 12 cross-stack links. There is no
built-in game path.

## What is not extracted yet

- Animated layers (water, steam, flames) and movies (`tMOV`) - each card yields
  still states only; the 43 PLST pictures not selected by any enumerated switch
  state are kept in `cards.json` for later passes. The 45 `B2_DATA.MHK` bitmaps
  are not referenced by any card and are not exported.
- `rspit` card 36 calls `activatePLST(3)` in its enter script but its `PLST`
  only contains index 1; extraction renders the valid PLST 1 and ignores the
  missing index (the script metadata keeps the raw list). Eight card links
  point to cards absent from the data (`bspit` 466, `jspit` 740 and five on
  `tspit`); they are marked `missing: true` and stay disabled in the gallery.
- Variable/state simulation and hotspot script side effects: link conditions
  are listed from switch branches, but the gallery does not run card scripts
  or track variables; hotspot scripts that enable/disable other hotspots or
  run timers are not replayed.

## Sources and credits

- **ScummVM** — Mohawk archive and Riven engine source used as the format and
  behaviour reference: <https://github.com/scummvm/scummvm> (GPL-3.0).
- **Riven Image File Format** — format notes for tBMP images, palettes and
  compression: <https://mystellany.com/riven/imageformat>.
- **Riven game data** — all card backgrounds, hotspots, scripts and names are
  read from the user's own copy of Riven; no game assets are included in this
  repository. Riven and Myst are trademarks of Cyan Worlds, Inc.; this project
  is not affiliated with or endorsed by Cyan Worlds.

## License

GPL-3.0 - see [LICENSE](LICENSE).

This extractor is an independent Python implementation; the sources above were
used as format references. It ships no game data.
