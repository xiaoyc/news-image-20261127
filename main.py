"""Draw a newspaper front page summing up Friday 27 November 2026.

Pure standard library (base64, os, struct, zlib). Reads 4-bit grayscale
bitmap font packs from the fonts/ directory next to this file, draws a
1024x1024 front page into a byte buffer, and writes it as a PNG to
$MAKEFUN_OUTPUT_DIR/entry.png (or /output/entry.png when unset).
Deterministic: no clock, no randomness, no network, no input files
beyond the shipped font packs.
"""

import base64
import os
import struct
import zlib

W = 1024
H = 1024
PAPER = (247, 242, 231)
INK = (16, 16, 16)
RED = (139, 26, 26)
SEA = (207, 224, 234)
LAND = (232, 220, 192)
LEFT = 44
RIGHT = 980
CW = RIGHT - LEFT


# ---------------------------------------------------------------- fonts

def load_font(name):
    """Load one font pack (see /tmp/genfonts.py for the pack format)."""
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "fonts", name + ".b64"), "r") as f:
        raw = base64.b64decode(f.read())
    ascent, descent, n = struct.unpack_from(">BBH", raw, 0)
    pos = 4
    glyphs = {}
    for _ in range(n):
        code, adv, w, h, xo, yo = struct.unpack_from(">HBBBbb", raw, pos)
        pos += 7
        nbytes = (w * h + 1) // 2
        data = raw[pos:pos + nbytes]
        pos += nbytes
        # Precompute the ink runs: (dx, dy, value 1..15) for every set pixel.
        runs = []
        for py in range(h):
            for px in range(w):
                i = py * w + px
                byte = data[i // 2]
                v = (byte >> 4) & 0xF if i % 2 == 0 else byte & 0xF
                if v:
                    runs.append((px, py, v))
        glyphs[code] = (adv, xo, yo, runs)
    space_adv = glyphs[32][0] if 32 in glyphs else 8
    return {"ascent": ascent, "descent": descent, "glyphs": glyphs,
            "space": space_adv}


def text_width(font, s):
    total = 0
    for ch in s:
        g = font["glyphs"].get(ord(ch))
        total += g[0] if g else font["space"]
    return total


def wrap_text(font, s, width):
    """Greedy word wrap; returns a list of lines that fit in width."""
    lines = []
    for para in s.split("\n"):
        words = para.split(" ")
        cur = ""
        for word in words:
            trial = word if not cur else cur + " " + word
            if text_width(font, trial) <= width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
    return lines


# ---------------------------------------------------------------- page

class Page:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.buf = bytearray(bytes(bg) * (w * h))

    def _idx(self, x, y):
        return (y * self.w + x) * 3

    def rect(self, x, y, w, h, color):
        r, g, b = color
        row = bytes((r, g, b)) * w
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        span = (x1 - x0) * 3
        fill = row[:span]
        for yy in range(y0, y1):
            i = self._idx(x0, yy)
            self.buf[i:i + span] = fill

    def hline(self, x, y, w, thick, color):
        self.rect(x, y, w, thick, color)

    def outline(self, x, y, w, h, thick, color):
        self.rect(x, y, w, thick, color)
        self.rect(x, y + h - thick, w, thick, color)
        self.rect(x, y, thick, h, color)
        self.rect(x + w - thick, y, thick, h, color)

    def _blend(self, x, y, color, v):
        if v == 0 or not (0 <= x < self.w and 0 <= y < self.h):
            return
        i = self._idx(x, y)
        r, g, b = color
        if v == 15:
            self.buf[i] = r
            self.buf[i + 1] = g
            self.buf[i + 2] = b
            return
        inv = 15 - v
        self.buf[i] = (r * v + self.buf[i] * inv) // 15
        self.buf[i + 1] = (g * v + self.buf[i + 1] * inv) // 15
        self.buf[i + 2] = (b * v + self.buf[i + 2] * inv) // 15

    def draw_text(self, font, s, x, y_top, color):
        """Draw s with its ascender-top at y_top; returns the width drawn."""
        pen = x
        glyphs = font["glyphs"]
        for ch in s:
            g = glyphs.get(ord(ch))
            if g is None:
                pen += font["space"]
                continue
            adv, xo, yo, runs = g
            ox = pen + xo
            oy = y_top + yo
            for dx, dy, v in runs:
                self._blend(ox + dx, oy + dy, color, v)
            pen += adv
        return pen - x

    def draw_centered(self, font, s, cx, y_top, color):
        w = text_width(font, s)
        return self.draw_text(font, s, cx - w // 2, y_top, color)

    def draw_wrapped(self, font, s, x, y, width, leading, color):
        lines = wrap_text(font, s, width)
        for i, line in enumerate(lines):
            self.draw_text(font, line, x, y + i * leading, color)
        return y + len(lines) * leading

    def circle(self, cx, cy, r, color):
        for dy in range(-r, r + 1):
            dx = int((r * r - dy * dy) ** 0.5)
            self.rect(cx - dx, cy + dy, 2 * dx + 1, 1, color)

    def line(self, x0, y0, x1, y1, color):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        x, y = x0, y0
        while True:
            self._blend(x, y, color, 15)
            if x == x1 and y == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy


# ---------------------------------------------------------------- png

def png_bytes(rgb, w, h):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(typ, data):
        out = struct.pack(">I", len(data)) + typ + data
        out += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


# ---------------------------------------------------------------- copy

MASTHEAD = "THE WORLD TODAY"
DATE_LEFT = "FRIDAY, 27 NOVEMBER 2026"
DATE_RIGHT = "WORLD EDITION"

LEAD_KICKER = "THE GULF"
LEAD_HEAD = "U.S. JET DISABLES SHIP DEFYING IRAN BLOCKADE"
LEAD_DECK = ("Tehran says its forces retook two seized tankers; drone strikes "
             "kill two Italians in Kuwait and hit a Saudi refinery; Brent crude "
             "jumps above $94")
LEAD_BODY = ("A U.S. military jet disabled a cargo ship in the Gulf of Oman after "
             "its crew tried to run the naval blockade of Iranian ports, U.S. "
             "Central Command said. Iran\u2019s navy chief claimed commandos had "
             "retaken two seized tankers; no one has confirmed it.")

SCHEMATIC_TITLE = "GULF FLASHPOINTS"
SCHEMATIC_LINES = [
    "KUWAIT \u2014 drone strike kills two Italians",
    "SAUDI ARABIA \u2014 refinery hit, one killed",
    "GULF OF OMAN \u2014 U.S. jet disables ship",
]
BRENT_LINE = "BRENT CRUDE $94.61 \u25b2 3.5%"

UKRAINE_KICKER = "UKRAINE"
UKRAINE_HEAD = ("Zelensky calls Trump\u2019s \u2018friend\u2019 label for Putin "
                "\u2018strange\u2019")
UKRAINE_BODY = ("President Volodymyr Zelensky questioned Donald Trump\u2019s "
                "description of Vladimir Putin as a friend in a BBC interview. "
                "Trump said Putin \u2018would like to make a deal\u2019 to end "
                "the war. Kyiv warned of a new mass strike on its power grid.")

EU_KICKER = "EUROPE"
EU_HEAD = "EU summit ends with no deal on budget or \u20ac45bn Ukraine loan"
EU_BODY = ("European Union leaders ended a marathon summit in Brussels without "
           "agreement on the bloc\u2019s 2028\u20132034 budget or a \u20ac45 "
           "billion loan for Ukraine in 2027. Talks move to a December summit.")

STORM_KICKER = "UNITED STATES"
STORM_HEAD = "Thanksgiving storm leaves 724,000 without power"
STORM_BODY = ("Heavy rain, flooding and high winds battered the U.S. East Coast "
              "on Thanksgiving, leaving more than 724,000 homes and businesses "
              "without power. New York postponed the Macy\u2019s parade to "
              "Saturday.")

TRADE_KICKER = "ECONOMY"
TRADE_HEAD = "U.S. trade deficit widens to a record $149.5bn"
TRADE_BODY = ("The U.S. goods trade deficit grew to $149.5 billion in October, "
              "the Census Bureau said, as imports hit a record $365.3 billion.")

GTA_KICKER = "ENTERTAINMENT"
GTA_HEAD = "GTA VI takes $3.8bn in a day, a record launch"
GTA_BODY = ("Grand Theft Auto VI made $3.8 billion in day-one sales, the "
            "biggest entertainment launch in history.")

SPACE_KICKER = "SPACE"
SPACE_HEAD = "FCC clears SpaceX plan for a million data centres"
SPACE_BODY = ("The FCC approved SpaceX\u2019s Starmind plan for up to a million "
              "orbital data centres for AI by 2040.")

BRIEFS_KICKER = "IN BRIEF"
BRIEFS = [
    "COURTS \u2014 Paris court orders Depardieu to stand trial on a 2018 "
    "rape charge.",
    "MEXICO \u2014 Mexico protested a U.S. DEA tip line asking Mexicans to "
    "report traffickers.",
    "HUNGER \u2014 U.N. agencies warned hunger will worsen in 16 countries, "
    "Sudan among them.",
]

FOOTER = ("THE WORLD TODAY \u00b7 FRIDAY 27 NOVEMBER 2026 \u00b7 All stories "
          "first reported on 27 November 2026")

ALSO = ("ALSO \u2014 400 flights were cancelled in the Thanksgiving storm "
        "\u00b7 Nine Ukrainian children returned from Russian-held areas "
        "\u00b7 Kyiv proposed a Black Sea ceasefire")


# ---------------------------------------------------------------- layout

def draw_schematic(p, fonts, x, y, w):
    """Stylised Gulf flashpoints box; returns the height used."""
    small = fonts["SMALL"]
    smallb = fonts["SMALLB"]
    p.outline(x, y, w, 1, 1, INK)
    p.draw_text(smallb, SCHEMATIC_TITLE, x + 8, y + 6, INK)
    gy = y + 22
    p.rect(x + 1, gy, w - 2, 38, SEA)
    p.rect(x + 1, gy + 38, w - 2, 22, LAND)
    p.outline(x, gy, w, 60, 1, INK)
    # Incident markers: Kuwait (upper left), ship (right, at sea),
    # refinery (lower, on land).
    p.circle(x + 34, gy + 16, 4, RED)
    p.circle(x + 252, gy + 22, 4, RED)
    p.circle(x + 120, gy + 49, 4, RED)
    p.draw_text(small, "KUWAIT", x + 44, gy + 10, INK)
    p.draw_text(small, "SHIP", x + 214, gy + 16, INK)
    p.draw_text(small, "JAZAN", x + 130, gy + 43, INK)
    ly = gy + 60 + 8
    for line in SCHEMATIC_LINES:
        p.draw_text(small, line, x + 8, ly, INK)
        ly += 15
    p.draw_text(smallb, BRENT_LINE, x + 8, ly + 2, RED)
    return ly + 2 + 16 - y


def story(p, fonts, x, y, w, kicker, head, body,
          head_leading=24, body_leading=19):
    """One story block: kicker, headline, body. Returns the y below it."""
    p.draw_text(fonts["SMALLB"], kicker, x, y, RED)
    y += 18
    y = p.draw_wrapped(fonts["SUB"], head, x, y, w, head_leading, INK)
    y += 6
    y = p.draw_wrapped(fonts["BODY"], body, x, y, w, body_leading, INK)
    return y


def build():
    fonts = {n: load_font(n) for n in
             ("MAST", "HEAD", "SUB", "BODY", "SMALL", "SMALLB")}
    p = Page(W, H, PAPER)
    p.outline(14, 14, W - 28, H - 28, 2, INK)
    p.outline(20, 20, W - 40, H - 40, 1, INK)

    # Masthead and dateline.
    p.draw_centered(fonts["MAST"], MASTHEAD, W // 2, 28, INK)
    p.hline(LEFT, 112, CW, 1, INK)
    p.draw_text(fonts["SMALLB"], DATE_LEFT, LEFT, 120, INK)
    rw = text_width(fonts["SMALLB"], DATE_RIGHT)
    p.draw_text(fonts["SMALLB"], DATE_RIGHT, RIGHT - rw, 120, INK)
    p.hline(LEFT, 144, CW, 3, INK)

    # Lead story.
    y = 158
    p.draw_text(fonts["SMALLB"], LEAD_KICKER, LEFT, y, RED)
    y += 20
    y = p.draw_wrapped(fonts["HEAD"], LEAD_HEAD, LEFT, y, CW, 36, INK)
    y += 8
    y = p.draw_wrapped(fonts["SUB"], LEAD_DECK, LEFT, y, CW, 25, INK)
    y += 12
    body_end = p.draw_wrapped(fonts["BODY"], LEAD_BODY, LEFT, y, 600, 20, INK)
    schem_h = draw_schematic(p, fonts, 664, y, 316)
    y = max(body_end, y + schem_h)
    y += 10
    p.hline(LEFT, y, CW, 1, INK)
    y += 12

    # Row 2: Ukraine and the EU summit.
    y2 = story(p, fonts, LEFT, y, 456, UKRAINE_KICKER, UKRAINE_HEAD,
               UKRAINE_BODY)
    y2 = max(y2, story(p, fonts, 524, y, 456, EU_KICKER, EU_HEAD, EU_BODY))
    y = y2 + 10
    p.hline(LEFT, y, CW, 1, INK)
    y += 12

    # Row 3: Thanksgiving storm and the trade deficit.
    y2 = story(p, fonts, LEFT, y, 456, STORM_KICKER, STORM_HEAD, STORM_BODY)
    y2 = max(y2, story(p, fonts, 524, y, 456, TRADE_KICKER, TRADE_HEAD,
                       TRADE_BODY))
    y = y2 + 10
    p.hline(LEFT, y, CW, 1, INK)
    y += 12

    # Row 4: GTA VI, SpaceX, and briefs.
    y2 = story(p, fonts, LEFT, y, 296, GTA_KICKER, GTA_HEAD, GTA_BODY)
    y2 = max(y2, story(p, fonts, 364, y, 296, SPACE_KICKER, SPACE_HEAD,
                       SPACE_BODY))
    by = y
    p.draw_text(fonts["SMALLB"], BRIEFS_KICKER, 684, by, RED)
    by += 18
    for brief in BRIEFS:
        by = p.draw_wrapped(fonts["SMALL"], brief, 684, by, 296, 15, INK)
        by += 5
    y2 = max(y2, by)
    y = y2 + 10
    p.hline(LEFT, y, CW, 1, INK)
    y += 10
    y = p.draw_wrapped(fonts["SMALL"], ALSO, LEFT, y, CW, 16, INK)

    # Footer.
    p.draw_centered(fonts["SMALL"], FOOTER, W // 2, y + 8, INK)
    return p


def main():
    p = build()
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "entry.png")
    data = png_bytes(p.buf, W, H)
    with open(path, "wb") as f:
        f.write(data)
    print("wrote %s (%d bytes)" % (path, len(data)))


if __name__ == "__main__":
    main()
