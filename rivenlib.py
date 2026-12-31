"""Riven: The Sequel to Myst (1997 PC) card/background data decoding.

Pure Python (no Blender imports).  Reads the original 5-CD/DVD PC release data
directly from a disc image or an extracted game folder.

File flow on the 5-CD English release (Red Orb, v1.02):
    Disc 1  DATA/B_DATA.MHK + DATA/B2_DATA.MHK (extra tBMPs 50000+),
            ALL/A_DATA.MHK (startup stack aspit), ALL/B_DATA1.MHK +
            ALL/J_DATA3.MHK (v1.02 patch layers)
    Disc 2  DATA/T_DATA.MHK
    Disc 3  DATA/J_DATA1.MHK + DATA/J_DATA2.MHK (split Jungle stack)
    Disc 4  DATA/G_DATA.MHK
    Disc 5  DATA/O_DATA.MHK + DATA/P_DATA.MHK + DATA/R_DATA.MHK (three stacks)
    ASSETS*/...       sound-only Mohawk archives (not needed here)

Each card's CARD resource holds scripts; the load/enter scripts call
activatePLST(index) to draw opaque pictures from the card's PLST list onto a
608x392 screen.  With variables at 0 (the default state) we can replay those
calls without running the whole game.  If no PLST is activated, picture 1 is
drawn (RivenCard::defaultLoadScript).

tBMP is an 8-bit paletted bitmap (BGR palette) using Riven's custom byte
compression (format 0x040a); uncompressed 8-bit (0x000a) and uncompressed
24-bit (0x0004, BGR rows) are also handled.

Format references:
- ScummVM Mohawk/Riven engine (GPL-3.0): https://github.com/scummvm/scummvm
- Riven Image File Format notes: https://mystellany.com/riven/imageformat
"""
import itertools
import os
import re
import struct

CARD_W = 608
CARD_H = 392

# Riven card script types
SCRIPT_LOAD = 6
SCRIPT_ENTER = 9

SCRIPT_TYPE_NAMES = {
    0: "mouseDown", 1: "mouseDrag", 2: "mouseUp", 3: "mouseEnter",
    4: "mouseInside", 5: "mouseLeave", 6: "cardLoad", 7: "cardLeave",
    8: "cardFrame", 9: "cardEnter", 10: "cardUpdate",
}

# Script command types we need
CMD_SWITCH = 8
CMD_CHANGE_STACK = 27
CMD_ACTIVATE_PLST = 39


# ---------------------------------------------------------------------------
# Source: CD image (2048-byte ISO9660) or extracted game folder
# ---------------------------------------------------------------------------

class Iso:
    """Minimal ISO9660 reader (2048-byte sectors) with case-insensitive lookup."""

    def __init__(self, path):
        self.path = str(path)
        self.f = open(self.path, "rb")
        self.f.seek(16 * 2048)
        if self.f.read(6) != b"\x01CD001":
            self.f.close()
            raise ValueError("%s is not an ISO9660 disc image" % os.path.basename(self.path))
        pvd = self.read(16 * 2048, 2048)
        root = pvd[156:190]
        self.root = (struct.unpack_from("<I", root, 2)[0],
                     struct.unpack_from("<I", root, 10)[0])
        self._dirs = {}

    def read(self, off, size):
        self.f.seek(off)
        return self.f.read(size)

    def entries(self, lba=None, size=None):
        if lba is None:
            lba, size = self.root
        key = (lba, size)
        cached = self._dirs.get(key)
        if cached is not None:
            return cached
        data = self.read(lba * 2048, size)
        out = {}
        pos = 0
        while pos + 33 <= len(data):
            rl = data[pos]
            if rl == 0:
                pos = (pos // 2048 + 1) * 2048
                continue
            rec = data[pos:pos + rl]
            if len(rec) < 34:
                break
            elba = struct.unpack_from("<I", rec, 2)[0]
            esize = struct.unpack_from("<I", rec, 10)[0]
            flags = rec[25]
            nl = rec[32]
            name = rec[33:33 + nl].decode("latin1", "replace").split(";")[0]
            if name not in ("\x00", "\x01", ".", ".."):
                out[name.upper()] = (elba, esize, flags)
            pos += rl
        self._dirs[key] = out
        return out

    def lookup(self, relpath):
        lba, size = self.root
        is_dir = True
        for part in relpath.split("/"):
            if not is_dir:
                return None
            ent = self.entries(lba, size).get(part.upper())
            if ent is None:
                return None
            lba, size, flags = ent
            is_dir = bool(flags & 2)
        return None if is_dir else (lba, size)

    def close(self):
        try:
            self.f.close()
        except OSError:
            pass


class RivenSource:
    """Riven disc 1 data: an ISO image or an extracted game folder."""

    def __init__(self, path):
        self.path = os.path.abspath(str(path))
        self.iso = None
        self._folder_files = None
        if os.path.isfile(self.path):
            self.iso = Iso(self.path)
        elif os.path.isdir(self.path):
            self._folder_files = {}
            for dirpath, _dirnames, filenames in os.walk(self.path):
                for fn in filenames:
                    self._folder_files.setdefault(fn.upper(), os.path.join(dirpath, fn))
        else:
            raise ValueError("source not found: %s" % self.path)

    def close(self):
        if self.iso is not None:
            self.iso.close()
            self.iso = None

    def find(self, relpath):
        """Return a location token for a data member, or None."""
        name = relpath.split("/")[-1].upper()
        if self.iso is None:
            p = self._folder_files.get(name)
            return ("file", p) if p else None
        hit = self.iso.lookup(relpath)
        if hit is None:
            # Fallback: look for the member basename anywhere in DATA/ and ALL/.
            for top in ("DATA", "ALL"):
                ent = self.iso.entries().get(top)
                if ent and (ent[2] & 2):
                    for ename, (elba, esize, eflags) in self.iso.entries(ent[0], ent[1]).items():
                        if ename == name and not (eflags & 2):
                            return ("iso", (elba, esize))
            return None
        return ("iso", hit)

    def read(self, relpath):
        loc = self.find(relpath)
        if loc is None:
            raise FileNotFoundError("%s not found in %s" % (relpath, self.path))
        kind, val = loc
        if kind == "file":
            with open(val, "rb") as fp:
                return fp.read()
        lba, size = val
        return self.iso.read(lba * 2048, size)

    def stack_archives(self):
        """Stack archives on this source as [(prefix, number, relpath, size)].

        Matches <P>_DATA.MHK and <P>_DATA<N>.MHK in DATA/ and ALL/ (the 1.02
        patches and split Jungle archives live there); *2_DATA extras such as
        B2_DATA.MHK are not stack archives and are skipped.
        """
        out = []
        if self.iso is not None:
            for top in ("DATA", "ALL"):
                ent = self.iso.entries().get(top)
                if not (ent and (ent[2] & 2)):
                    continue
                for name, (lba, size, flags) in self.iso.entries(ent[0], ent[1]).items():
                    m = STACK_ARCHIVE_RE.match(name)
                    if m and not (flags & 2):
                        num = int(m.group(2)) if m.group(2) else 0
                        out.append((m.group(1), num, top + "/" + name, size))
        else:
            for name, path in self._folder_files.items():
                m = STACK_ARCHIVE_RE.match(name)
                if m:
                    num = int(m.group(2)) if m.group(2) else 0
                    out.append((m.group(1), num, "DATA/" + name, os.path.getsize(path)))
        return sorted(out)


# ---------------------------------------------------------------------------
# Mohawk MHK archive
# ---------------------------------------------------------------------------

class MhkArchive:
    """A Mohawk archive (MHWK/RSRC v1) parsed into resource tables."""

    def __init__(self, data, name=""):
        self.data = data
        self.name = name
        if len(data) < 28 or data[:4] != b"MHWK" or data[8:12] != b"RSRC":
            raise ValueError("not a Mohawk archive")
        version = struct.unpack_from(">H", data, 12)[0]
        if version != 0x100:
            raise ValueError("unsupported Mohawk version 0x%x" % version)
        _rsrc_size, abs_off = struct.unpack_from(">II", data, 16)
        ft_off, _ft_size = struct.unpack_from(">HH", data, 24)
        pos = abs_off + ft_off
        count = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        files = []
        for _ in range(count):
            off, sz, szhi, flags, _unk = struct.unpack_from(">IHBBH", data, pos)
            pos += 10
            size = sz | (szhi << 16) | ((flags & 7) << 24)
            files.append((off, size))
        str_off, ntypes = struct.unpack_from(">HH", data, abs_off)
        self.types = {}
        p = abs_off + 4
        for _ in range(ntypes):
            tag = data[p:p + 4].decode("latin1")
            rt_off, nt_off = struct.unpack_from(">HH", data, p + 4)
            p += 8
            q = abs_off + nt_off
            ncount = struct.unpack_from(">H", data, q)[0]
            q += 2
            names = {}
            for _ in range(ncount):
                noff, idx = struct.unpack_from(">HH", data, q)
                q += 4
                s = abs_off + str_off + noff
                e = data.find(b"\0", s)
                names[idx] = data[s:e].decode("latin1")
            q = abs_off + rt_off
            rcount = struct.unpack_from(">H", data, q)[0]
            q += 2
            res = {}
            for _ in range(rcount):
                rid, idx = struct.unpack_from(">HH", data, q)
                q += 4
                if not (1 <= idx <= len(files)):
                    raise ValueError("bad file table index in %s" % tag)
                off, size = files[idx - 1]
                res[rid] = (off, size, names.get(idx, ""))
            self.types[tag] = res

    def ids(self, tag):
        return sorted(self.types.get(tag, {}))

    def has(self, tag, rid):
        return rid in self.types.get(tag, {})

    def resource(self, tag, rid):
        return self.types[tag][rid]

    def slice(self, tag, rid):
        off, size, _name = self.types[tag][rid]
        return self.data[off:off + size]

    def read_bytes(self, tag, rid):
        return self.slice(tag, rid)


class StackArchive:
    """One Riven stack assembled from one or more layered MHK archives.

    Archives are kept in priority order (1.02 patch first, then higher data
    numbers, matching the game's Data3 > Data2 > Data1 precedence); resource
    ids are the union across the layers.
    """

    def __init__(self, archives):
        self.archives = list(archives)
        self.name = "+".join(a.name for a in self.archives)

    def _find(self, tag, rid):
        for a in self.archives:
            if a.has(tag, rid):
                return a
        raise KeyError("%s %d not found in %s" % (tag, rid, self.name))

    def ids(self, tag):
        out = set()
        for a in self.archives:
            out.update(a.ids(tag))
        return sorted(out)

    def has(self, tag, rid):
        return any(a.has(tag, rid) for a in self.archives)

    def resource(self, tag, rid):
        return self._find(tag, rid).resource(tag, rid)

    def slice(self, tag, rid):
        return self._find(tag, rid).slice(tag, rid)

    def read_bytes(self, tag, rid):
        return self.slice(tag, rid)


# ---------------------------------------------------------------------------
# Riven tBMP decoder
# ---------------------------------------------------------------------------

class RivenDecodeError(Exception):
    pass


def _unpack_riven(data, pos, width, height, bpr):
    """Decode Riven's tBMP byte-compression into bpr*height palette indices."""
    n = len(data)
    out = bytearray()
    target = bpr * height
    pos += 4  # u32 buffer size / unknown

    def r8():
        nonlocal pos
        if pos >= n:
            raise RivenDecodeError("compressed stream ended early")
        v = data[pos]
        pos += 1
        return v

    def put(v):
        out.append(v & 0xFF)

    def pixel_minus(m):
        if m <= 0 or len(out) < m:
            raise RivenDecodeError("pixel back-reference underflow")
        out.append(out[-m])

    def duplet_plus(m):
        if len(out) < 2:
            raise RivenDecodeError("duplet back-reference underflow")
        put(out[-2] + m)

    def duplet_minus(m):
        if len(out) < 2:
            raise RivenDecodeError("duplet back-reference underflow")
        put(out[-2] - m)

    def sub_command(cmd):
        m = cmd & 0x0F
        if 0x01 <= cmd <= 0x0F:
            pixel_minus(m * 2); pixel_minus(m * 2)
        elif cmd == 0x10:
            pixel_minus(2); put(r8())
        elif 0x11 <= cmd <= 0x1F:
            pixel_minus(2); pixel_minus(m)
        elif 0x20 <= cmd <= 0x2F:
            pixel_minus(2); duplet_plus(m)
        elif 0x30 <= cmd <= 0x3F:
            pixel_minus(2); duplet_minus(m)
        elif cmd == 0x40:
            put(r8()); pixel_minus(2)
        elif 0x41 <= cmd <= 0x4F:
            pixel_minus(m); pixel_minus(2)
        elif cmd == 0x50:
            put(r8()); put(r8())
        elif 0x51 <= cmd <= 0x57:
            pixel_minus(cmd & 7); put(r8())
        elif 0x59 <= cmd <= 0x5F:
            put(r8()); pixel_minus(cmd & 7)
        elif 0x60 <= cmd <= 0x6F:
            put(r8()); duplet_plus(m)
        elif 0x70 <= cmd <= 0x7F:
            put(r8()); duplet_minus(m)
        elif 0x80 <= cmd <= 0x8F:
            duplet_plus(m); pixel_minus(2)
        elif 0x90 <= cmd <= 0x9F:
            duplet_plus(m); put(r8())
        elif cmd == 0xA0:
            p = r8(); duplet_plus(p >> 4); duplet_plus(p & 0xF)
        elif cmd == 0xB0:
            p = r8(); duplet_plus(p >> 4); duplet_minus(p & 0xF)
        elif 0xC0 <= cmd <= 0xCF:
            duplet_minus(m); pixel_minus(2)
        elif 0xD0 <= cmd <= 0xDF:
            duplet_minus(m); put(r8())
        elif cmd == 0xE0:
            p = r8(); duplet_minus(p >> 4); duplet_plus(p & 0xF)
        elif cmd in (0xF0, 0xFF):
            p = r8(); duplet_minus(p >> 4); duplet_minus(p & 0xF)
        elif cmd == 0xFC:
            b1 = r8()
            b2 = r8()
            m1 = ((b1 & 3) << 8) + b2
            for _ in range((b1 >> 3) + 1):
                pixel_minus(m1); pixel_minus(m1)
            pixel_minus(m1)
            if (b1 & 4) == 0:
                put(r8())
            else:
                pixel_minus(m1)
        elif 0xA4 <= cmd <= 0xAF or 0xB4 <= cmd <= 0xBF or 0xE4 <= cmd <= 0xEF or 0xF4 <= cmd <= 0xFB:
            # NDUPLETS(3..13) + optional literal byte
            if cmd <= 0xA7:
                cnt, rle_lit = 3, True
            elif cmd <= 0xAB:
                cnt, rle_lit = 4, False
            elif cmd <= 0xAF:
                cnt, rle_lit = 5, True
            elif cmd <= 0xB7:
                cnt, rle_lit = 6, False
            elif cmd <= 0xBB:
                cnt, rle_lit = 7, True
            elif cmd <= 0xBF:
                cnt, rle_lit = 8, False
            elif cmd <= 0xE7:
                cnt, rle_lit = 9, True
            elif cmd <= 0xEB:
                cnt, rle_lit = 10, False
            elif cmd <= 0xEF:
                cnt, rle_lit = 11, True
            elif cmd <= 0xF7:
                cnt, rle_lit = 12, False
            else:
                cnt, rle_lit = 13, True
            m1 = ((cmd & 3) << 8) + r8()
            for _ in range(cnt):
                pixel_minus(m1)
            if rle_lit:
                put(r8())
        else:
            raise RivenDecodeError("unknown Riven subcommand 0x%02x" % cmd)

    while pos < n and len(out) < target:
        cmd = r8()
        if cmd == 0:
            break
        elif 1 <= cmd <= 0x3F:
            for _ in range(cmd):
                put(r8()); put(r8())
        elif 0x40 <= cmd <= 0x7F:
            if len(out) < 2:
                raise RivenDecodeError("duplet repeat underflow")
            p0, p1 = out[-2], out[-1]
            for _ in range(cmd - 0x40):
                put(p0); put(p1)
        elif 0x80 <= cmd <= 0xBF:
            if len(out) < 4:
                raise RivenDecodeError("quad repeat underflow")
            p0, p1, p2, p3 = out[-4], out[-3], out[-2], out[-1]
            for _ in range(cmd - 0x80):
                put(p0); put(p1); put(p2); put(p3)
        else:
            for _ in range(cmd - 0xC0):
                sub_command(r8())
    if len(out) < target:
        raise RivenDecodeError("decoded %d bytes, expected %d" % (len(out), target))
    return bytes(out[:target])


def decode_tbmp(data, off, size):
    """Decode a tBMP resource to (width, height, RGB bytes top-first)."""
    b = data[off:off + size]
    if len(b) < 8:
        raise RivenDecodeError("tBMP too short")
    width, height, bpr, fmt = struct.unpack_from(">HHhH", b, 0)
    width &= 0x3FFF
    height &= 0x3FFF
    bpr &= 0x3FFE
    pos = 8
    bpp_code = fmt & 7
    bpp = {0: 1, 1: 4, 2: 8, 3: 16, 4: 24}.get(bpp_code, 0)
    pack = fmt & 0x0F00
    draw = fmt & 0x00F0
    if draw != 0:
        raise RivenDecodeError("unsupported tBMP draw mode 0x%x" % draw)
    palette = None
    if (fmt & 8) or (pack == 0x400 and bpp == 8):
        pos += 4  # table size (0x0304), rgb bits (0x18), color count (0xff)
        if pos + 768 > len(b):
            raise RivenDecodeError("tBMP palette truncated")
        palette = [None] * 256
        for i in range(256):
            bl, g, r = b[pos], b[pos + 1], b[pos + 2]
            pos += 3
            palette[i] = (r, g, bl)
    if pack == 0x400:
        if bpp != 8:
            raise RivenDecodeError("Riven packing requires 8 bpp")
        raw = _unpack_riven(b, pos, width, height, bpr)
    elif pack == 0:
        raw = b[pos:pos + bpr * height]
        if len(raw) < bpr * height:
            raise RivenDecodeError("tBMP pixel data truncated")
    else:
        raise RivenDecodeError("unsupported tBMP packing 0x%x" % pack)

    out = bytearray(width * height * 3)
    o = 0
    if bpp == 8:
        if palette is None:
            raise RivenDecodeError("8 bpp tBMP without palette")
        for y in range(height):
            row = raw[y * bpr:y * bpr + width]
            for idx in row:
                r, g, bl = palette[idx]
                out[o] = r; out[o + 1] = g; out[o + 2] = bl
                o += 3
    elif bpp == 24:
        for y in range(height):
            row = raw[y * bpr:y * bpr + width * 3]
            rgb = bytearray(width * 3)
            rgb[0::3] = row[2::3]
            rgb[1::3] = row[1::3]
            rgb[2::3] = row[0::3]
            out[o:o + width * 3] = rgb
            o += width * 3
    else:
        raise RivenDecodeError("unsupported tBMP bit depth %d" % bpp)
    return width, height, bytes(out)


# ---------------------------------------------------------------------------
# Card scripts, PLST, HSPT
# ---------------------------------------------------------------------------

def _read_script(b, p):
    """Read one Riven command list; returns (commands, new_pos)."""
    if p + 2 > len(b):
        raise ValueError("script truncated")
    n = struct.unpack_from(">H", b, p)[0]
    p += 2
    out = []
    for _ in range(n):
        if p + 2 > len(b):
            raise ValueError("script command truncated")
        typ = struct.unpack_from(">H", b, p)[0]
        p += 2
        if typ == CMD_SWITCH:
            if p + 6 > len(b):
                raise ValueError("switch command truncated")
            _unk, var, nb = struct.unpack_from(">3H", b, p)
            p += 6
            branches = []
            for _ in range(nb):
                val = struct.unpack_from(">H", b, p)[0]
                p += 2
                sub, p = _read_script(b, p)
                branches.append((val, sub))
            out.append(("switch", var, branches))
        elif typ == CMD_CHANGE_STACK:
            if p + 8 > len(b):
                raise ValueError("changeStack truncated")
            _argc, stack_id, card_id = struct.unpack_from(">HHI", b, p)
            p += 8
            out.append(("changeStack", stack_id, card_id))
        else:
            if p + 2 > len(b):
                raise ValueError("command argc truncated")
            argc = struct.unpack_from(">H", b, p)[0]
            p += 2
            if p + argc * 2 > len(b):
                raise ValueError("command args truncated")
            args = struct.unpack_from(">%dH" % argc, b, p) if argc else ()
            p += argc * 2
            out.append(("cmd", typ, args))
    return out, p


def _read_script_list(b, p):
    """Read a Mohawk/Riven script list (count, then type + command list)."""
    if p + 2 > len(b):
        raise ValueError("script list truncated")
    n = struct.unpack_from(">H", b, p)[0]
    p += 2
    out = []
    for _ in range(n):
        if p + 2 > len(b):
            raise ValueError("script type truncated")
        stype = struct.unpack_from(">H", b, p)[0]
        p += 2
        script, p = _read_script(b, p)
        out.append((stype, script))
    return out, p


def parse_card(data):
    """Parse a CARD resource into name_id, zip_mode and scripts."""
    if len(data) < 6:
        raise ValueError("CARD resource too short")
    name_id, zip_mode, nscripts = struct.unpack_from(">HHH", data, 0)
    scripts, _p = _read_script_list(data, 4)
    if len(scripts) != nscripts:
        raise ValueError("CARD script count mismatch")
    return {"name_id": struct.unpack(">h", struct.pack(">H", name_id))[0],
            "zip_mode": zip_mode, "scripts": scripts}


def parse_plst(data):
    """Parse a PLST resource into [{index, tbmp, rect:[l,t,r,b]}]."""
    if len(data) < 2:
        raise ValueError("PLST resource too short")
    n = struct.unpack_from(">H", data, 0)[0]
    if 2 + n * 12 > len(data):
        raise ValueError("PLST resource truncated")
    out = []
    for i in range(n):
        idx, tid, l, t, r, b = struct.unpack_from(">6H", data, 2 + i * 12)
        out.append({"index": idx, "tbmp": tid, "rect": [l, t, r, b]})
    return out


def parse_hspt(data, include_scripts=False):
    """Parse an HSPT resource into hotspot rectangles and flags.

    With include_scripts=True each hotspot also carries its script list.
    """
    if len(data) < 2:
        raise ValueError("HSPT resource too short")
    n = struct.unpack_from(">H", data, 0)[0]
    p = 2
    out = []
    for _ in range(n):
        if p + 22 > len(data):
            raise ValueError("HSPT hotspot truncated")
        blst_id, name_id, l, t, r, b, u0, cursor, index, trans, flags = struct.unpack_from(">Hh4hHHHhH", data, p)
        p += 22
        scripts, p = _read_script_list(data, p)
        if l < r and t < b:
            rect = [l, t, r, b]
        else:
            rect = None
        item = {"blst_id": blst_id, "name_id": name_id, "rect": rect,
                "u0": u0, "cursor": cursor, "index": index,
                "transition": trans, "flags": flags}
        if include_scripts:
            item["scripts"] = scripts
        out.append(item)
    return out


def _get_script(scripts, stype):
    for t, script in scripts:
        if t == stype:
            return script
    return []


def evaluate_plst(script, variables=None):
    """Replay activatePLST calls in a script (variables default to 0)."""
    values = variables or {}
    out = []
    for cmd in script:
        if cmd[0] == "switch":
            _kind, var, branches = cmd
            want = values.get(var, 0)
            chosen = None
            default = None
            for value, sub in branches:
                if value == 0xFFFF:
                    default = sub
                elif value == want and chosen is None:
                    chosen = sub
            sub = chosen if chosen is not None else default
            if sub:
                out.extend(evaluate_plst(sub, values))
        elif cmd[0] == "cmd" and cmd[1] == CMD_ACTIVATE_PLST and cmd[2]:
            out.append(cmd[2][0])
    return out


def default_picture_indices(card, variables=None):
    """PLST indices drawn when entering a card with the given variables."""
    sel = evaluate_plst(_get_script(card["scripts"], SCRIPT_LOAD), variables)
    if not sel:
        sel = [1]  # RivenCard::defaultLoadScript
    sel += evaluate_plst(_get_script(card["scripts"], SCRIPT_ENTER), variables)
    return sel


NAME_RESOURCES = {1: "card", 2: "hotspot", 3: "external", 4: "variable", 5: "stack"}

# Riven stack prefixes (used in <prefix>_Data.mhk file names)
STACK_INFO = {
    "aspit": ("Atrus / start", "a"),
    "bspit": ("Boiler Island", "b"),
    "gspit": ("Garden Island", "g"),
    "jspit": ("Jungle Island", "j"),
    "ospit": ("Survey Island", "o"),
    "pspit": ("Prison Island", "p"),
    "rspit": ("Riven", "r"),
    "tspit": ("Temple Island", "t"),
}


def clean_name(name):
    """Strip Riven's 0xBD sort-key wrapping around debug names."""
    return name.strip("\xbd")


def parse_name_list(data):
    """Parse a Riven NAME resource (u16 count, offsets, index, strings)."""
    if len(data) < 2:
        raise ValueError("NAME resource too short")
    n = struct.unpack_from(">H", data, 0)[0]
    if 2 + 4 * n > len(data):
        raise ValueError("NAME resource truncated")
    offsets = struct.unpack_from(">%dH" % n, data, 2) if n else ()
    base = 2 + 4 * n
    out = []
    for off in offsets:
        s = base + off
        e = data.find(b"\0", s)
        if e < 0:
            raise ValueError("NAME string not terminated")
        out.append(data[s:e].decode("latin1"))
    return out


def load_name_lists(archive):
    """Return the archive's NAME lists keyed by kind (card/hotspot/...)."""
    out = {}
    for rid, kind in NAME_RESOURCES.items():
        if archive.has("NAME", rid):
            out[kind] = [clean_name(s) for s in parse_name_list(archive.read_bytes("NAME", rid))]
        else:
            out[kind] = []
    return out


def _collect_links(script, conditions, out):
    """Collect card/changeStack navigation commands with their switch conditions."""
    for cmd in script:
        if cmd[0] == "switch":
            _kind, var, branches = cmd
            for value, sub in branches:
                cond = {"var": var, "value": value}
                _collect_links(sub, conditions + [cond], out)
        elif cmd[0] == "changeStack":
            out.append({"kind": "stack", "stack_id": cmd[1],
                        "global_card": cmd[2], "conditions": list(conditions)})
        elif cmd[0] == "cmd" and cmd[1] == 2 and cmd[2]:
            out.append({"kind": "card", "target": cmd[2][0],
                        "conditions": list(conditions)})


def parse_rmap(archive):
    """Return the archive's RMAP table (global card ids indexed by local id)."""
    if not archive.has("RMAP", 1):
        return []
    data = archive.read_bytes("RMAP", 1)
    return list(struct.unpack(">%dI" % (len(data) // 4), data[:len(data) // 4 * 4]))


def card_info(archive, card_id, variables=None, names=None):
    """Decode card metadata: PLST, default picture indices and hotspots."""
    plst = parse_plst(archive.read_bytes("PLST", card_id))
    card = parse_card(archive.read_bytes("CARD", card_id))
    indices = default_picture_indices(card, variables)
    hotspots = []
    if archive.has("HSPT", card_id):
        hotspots = parse_hspt(archive.read_bytes("HSPT", card_id), include_scripts=True)
    stack_names = (names or {}).get("stack", [])
    for h in hotspots:
        links = []
        for stype, script in h.pop("scripts", []):
            found = []
            _collect_links(script, [], found)
            for lk in found:
                lk["script_type"] = stype
                lk["script"] = SCRIPT_TYPE_NAMES.get(stype, str(stype))
                if lk["kind"] == "card":
                    target = lk["target"]
                    lk["missing"] = not (archive.has("CARD", target) and archive.has("PLST", target))
                    lk["self"] = target == card_id
                else:
                    sid = lk["stack_id"]
                    lk["stack"] = stack_names[sid] if 0 <= sid < len(stack_names) else ""
                    lk["resolved"] = False
                links.append(lk)
        h["links"] = links
    info = {"card": card_id, "name_id": card["name_id"], "zip_mode": card["zip_mode"],
            "pictures": plst, "default_pictures": indices, "hotspots": hotspots}
    if names is not None:
        cn = names.get("card", [])
        hn = names.get("hotspot", [])
        nid = card["name_id"]
        info["card_name"] = cn[nid] if 0 <= nid < len(cn) else ""
        for h in hotspots:
            hid = h["name_id"]
            h["name"] = hn[hid] if 0 <= hid < len(hn) else ""
    return info


def _collect_switch_values(script, out):
    """Collect variable ids and branch values used by switches in a script."""
    for cmd in script:
        if cmd[0] == "switch":
            _kind, var, branches = cmd
            vals = [v for v, _sub in branches if v != 0xFFFF]
            if vals:
                out.setdefault(var, set()).update(vals)
            for _v, sub in branches:
                _collect_switch_values(sub, out)


def card_states(archive, card_id, limit_per_card=512):
    """Enumerate distinct PLST picture selections for a card's script states.

    The default state (all switch variables 0) is always first.  Other states
    are discovered by enumerating the branch values of the switch variables in
    the card's load/enter scripts; 'variables' holds only non-zero assignments.
    """
    card = parse_card(archive.read_bytes("CARD", card_id))
    load = _get_script(card["scripts"], SCRIPT_LOAD)
    enter = _get_script(card["scripts"], SCRIPT_ENTER)

    def selection(values):
        sel = evaluate_plst(load, values) or [1]
        sel += evaluate_plst(enter, values)
        return sel

    states = []
    seen = set()

    def add(variables, sel):
        key = tuple(sel)
        if key in seen:
            return
        seen.add(key)
        states.append({"variables": variables, "pictures": list(sel)})

    add({}, selection({}))
    switches = {}
    _collect_switch_values(load, switches)
    _collect_switch_values(enter, switches)
    variables = sorted(switches)
    if variables:
        combos = itertools.product(*[sorted(switches[v]) for v in variables])
        for i, combo in enumerate(combos):
            if i >= limit_per_card:
                break
            values = dict(zip(variables, combo))
            add({str(v): int(val) for v, val in values.items() if val != 0},
                selection(values))
    return states


def compose_pictures(archive, pictures, indices):
    """Draw PLST pictures `indices` over a black 608x392 screen; returns RGB."""
    by_index = {p["index"]: p for p in pictures}
    screen = bytearray(CARD_W * CARD_H * 3)
    for idx in indices:
        pic = by_index.get(idx)
        if pic is None:
            continue  # rspit card 36 calls activatePLST(3) but only PLST 1 exists
        tid = pic["tbmp"]
        if not archive.has("tBMP", tid):
            raise ValueError("tBMP %d not found" % tid)
        raw = archive.read_bytes("tBMP", tid)
        w, h, rgb = decode_tbmp(raw, 0, len(raw))
        left, top = pic["rect"][0], pic["rect"][1]
        if left >= CARD_W or top >= CARD_H:
            continue
        cw = min(w, CARD_W - left)
        ch = min(h, CARD_H - top)
        for y in range(ch):
            src = y * w * 3
            dst = ((top + y) * CARD_W + left) * 3
            screen[dst:dst + cw * 3] = rgb[src:src + cw * 3]
    return bytes(screen)


def compose_card(archive, card_id, variables=None, names=None):
    """Composite a card's default pictures at 608x392; returns (rgb, info)."""
    info = card_info(archive, card_id, variables, names)
    return compose_pictures(archive, info["pictures"], info["default_pictures"]), info


# ---------------------------------------------------------------------------
# Disc convenience loader
# ---------------------------------------------------------------------------

STACK_ARCHIVE_RE = re.compile(r"^([A-Z])_DATA(\d*)\.MHK$")


def stack_id_from_name(archive_name):
    """Stack id (e.g. bspit) for a <prefix>_DATA...MHK archive name."""
    prefix = archive_name[:1].lower()
    for sid, (_title, pref) in STACK_INFO.items():
        if pref == prefix:
            return sid
    return ""


def stack_id_from_prefix(prefix):
    """Stack id (e.g. bspit) for a single-letter data-file prefix ('B')."""
    return stack_id_from_name(prefix)


def _load_stack_archives(src, files, prefix):
    """Load and layer this source's stack archives for one prefix letter."""
    loaded = []
    for pref, num, relpath, _size in files:
        if pref == prefix:
            loaded.append((num, MhkArchive(src.read(relpath), relpath.split("/")[-1])))
    loaded.sort(key=lambda item: -item[0])
    return StackArchive([arc for _num, arc in loaded])


class RivenDisc:
    """One Riven disc (ISO or extracted folder) with its primary stack archive.

    Disc layouts vary: single archives (T_DATA on Disc 2, G_DATA on Disc 4),
    split stacks (Jungle = J_DATA1 + J_DATA2 + optional 1.02 patch J_DATA3),
    layered patches (B_DATA1 over B_DATA) and several independent stacks on
    one disc (Disc 5 = O_DATA, P_DATA, R_DATA).  Here the primary stack is the
    prefix group with the largest total archive size; use extract_riven's
    merged --out mode to get every stack from every disc.
    """

    def __init__(self, source):
        self.source = RivenSource(source)
        try:
            files = self.source.stack_archives()
            groups = {}
            for pref, _num, _relpath, size in files:
                groups[pref] = groups.get(pref, 0) + size
            if not groups:
                raise ValueError("%s has no DATA/?_DATA.MHK stack archive" % self.source.path)
            self.prefix = max(groups, key=lambda p: (groups[p], p))
            self.main = _load_stack_archives(self.source, files, self.prefix)
            self.extra = None
            self.startup = None
            extra_name = self.prefix + "2_DATA.MHK"
            if self.source.find("DATA/" + extra_name):
                self.extra = MhkArchive(self.source.read("DATA/" + extra_name), extra_name)
            if self.prefix != "A" and "A" in groups:
                self.startup = _load_stack_archives(self.source, files, "A")
        except Exception:
            self.source.close()
            raise

    def close(self):
        self.source.close()

    def stack_id(self):
        """Stack id (e.g. bspit) inferred from the primary archive prefix."""
        return stack_id_from_prefix(self.prefix)

    def card_ids(self):
        """Sorted card ids that have both a CARD script and a PLST list."""
        return sorted(set(self.main.ids("PLST")) & set(self.main.ids("CARD")))
