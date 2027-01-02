#!/usr/bin/env python3
"""Derive the whole mascot family from one master cutout.

    python3 make-mascots.py            # write every asset and patch both kits
    python3 make-mascots.py --check    # change nothing; report what would differ

The family is not nine drawings. It is one bee in nine colourways: the body
is identical throughout and only the wings, the stripe and the antenna tips
carry the product colour. So the eight product bees are derived here rather
than drawn, which is the only way they stay a set when the master changes.
Redraw one by hand and it drifts from the other eight the same way a
hand-exported favicon drifts from the mark.

What it does, from source/bee-veehive-master.webp:

  1. Lifts the wings to 85% opacity. The master's wings sit near 68%, which
     reads as intended on white but composites down to charcoal on the kit's
     dark cards. The curve is alpha' = 255*(1-(1-a/255)**P), which pins both
     0 and 255, so wing highlights never clamp and the antialiased fringe is
     left where it is. A flat multiply blows out the top of the wing's own
     shading; a gamma steep enough to move the mid-tones hardens every edge
     in the cutout.
  2. Segments it into body / wings / stripe / tips / stalks / eyes.
  3. Tints each region by mapping its OWN luminance onto a ramp built from
     the product colour, so the felt shading and the form survive the colour
     change instead of being flood-filled.
  4. Writes the 9-cell sprite, embeds it in both copies of the kit, and
     writes the mascot and agent PNGs.

On the segmentation, because it is the part that looks easy and is not: the
antenna balls are the same yellow as the body, so position alone mislabels
the top of the head, and connected components alone mislabel the yellow
below the stripe. What separates them is shape and place - the balls are
square-ish and high, the under-stripe piece is wide, flat and low. See
is_tip().

Needs Pillow and cwebp (brew install webp).
"""
import base64
import io
import math
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
MASTER = os.path.join(HERE, 'source', 'bee-veehive-master.webp')

CELL = 128                 # one sprite cell, square
ART = (99, 94)             # the bee inside it, sized so its felt body matches
TOP = 12                   # ...the 67-69px body the original seven carried
WING_TARGET = 216.75       # mean wing alpha to aim for, 255 scale (85%)
WEBP_Q = 90                # lands the sheet within a few hundred bytes of the
                           # hand-made one it replaced

# name, wing pastel, accent (tips), stripe, kit PNG, agents PNG
# The house bee is last and takes no tint. Wing pastels are the family's
# established ones; tips and stripes are the brand hex. HiveCouncil's pastel
# is derived, not picked: its brand hue at the mean saturation and lightness
# of the other seven.
FAMILY = [
    # key, wing pastel, accent (tips + the card's dot), stripe,
    # kit PNG, agents PNG, agent name, product label
    ('mpliphi',     '#C0F0D8', '#2C573E', '#2C573E', 'mascot-mpliphi',     'bee-mpliphi',     'ND',      'Mpliphi'),
    ('snapapro',    '#F09C9C', '#DC2626', '#90180C', 'mascot-snapapro',    'bee-snapapro',    'Taj',     'SnapaPro'),
    ('hivestudio',  '#C0A8F0', '#7C3AED', '#5B21B6', 'mascot-hivestudio',  'bee-studio',      'Chaks',   'HiveStudio'),
    ('hivelink',    '#9CB4F0', '#2563EB', '#1D4ED8', 'mascot-hivelink',    'bee-hivelink',    'AK',      'HiveLink'),
    ('hivemind',    '#F0CC84', '#FFB020', '#7A4A00', 'mascot-hivemind',    'bee-mind',        'Mira',    'HiveMind'),
    ('hivedocs',    '#84C0B4', '#0D9488', '#0F5F58', 'mascot-hivedocs',    'bee-hivedocs',    'Dex',     'HiveDocs'),
    ('hivefront',   '#F09CC0', '#EC4899', '#9D2A63', 'mascot-hivefront',   'bee-front',       'Kel',     'HiveFront'),
    ('hivecouncil', '#EBB29B', '#C2410C', '#7C2808', 'mascot-hivecouncil', 'bee-hivecouncil', 'Council', 'HiveCouncil'),
    # The house bee takes no tint; its card's dot is the ink grey.
    ('veehive',     None,      '#334155', None,      'mascot-veehive',     'bee-veehive',     '\u2014', 'Veehive'),
]

KITS = ('public/brand/index.html',
        'assets/brand/guidelines/veehive-brand-kit.html')

# bee-veehive is only ever the footer bee at 34px, so 128 is already ~3.7x.
AGENT_SIZE = {'veehive': 128}
MASCOT_PX = 256            # matches every other mascot download
BUSINESS_CARD = 'hivefront'   # the bee the business cards carry


def hex_rgb(s):
    s = s.lstrip('#')
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def trimmed(im):
    return im.crop(im.split()[3].point(lambda a: 255 if a > 16 else 0).getbbox())


def classify(r, g, b):
    mx, mn = max(r, g, b), min(r, g, b)
    lum = .299 * r + .587 * g + .114 * b
    sat = 0 if mx == 0 else (mx - mn) / mx
    return lum, sat


def lift_wings(im):
    """Raise wing opacity to WING_TARGET without clamping or hardening edges."""
    alpha = im.split()[3]

    def wing_mean(a_channel):
        px = im.load()
        ap = a_channel.load()
        vals = []
        for y in range(0, im.height, 2):
            for x in range(0, im.width, 2):
                a = ap[x, y]
                if a < 20:
                    continue
                lum, sat = classify(*px[x, y][:3])
                if lum > 170 and sat < .45:
                    vals.append(a)
        return sum(vals) / len(vals)

    base = wing_mean(alpha)
    # Solve the exponent so the wing mean lands on target; binary search
    # because the classifier re-buckets pixels as they brighten.
    lo, hi = 200.0, 247.0
    for _ in range(12):
        mid = (lo + hi) / 2
        p = math.log(1 - mid / 255) / math.log(1 - base / 255)
        lut = [round(255 * (1 - (1 - i / 255) ** p)) for i in range(256)]
        if wing_mean(alpha.point(lut)) < WING_TARGET:
            lo = mid
        else:
            hi = mid
    p = math.log(1 - (lo + hi) / 2 / 255) / math.log(1 - base / 255)
    lut = [round(255 * (1 - (1 - i / 255) ** p)) for i in range(256)]
    out = im.copy()
    out.putalpha(alpha.point(lut))
    return out, p, base


def components(flags, W, H):
    """4-connected labelling over a boolean list. Returns labels and, per
    component, (count, sum_x, sum_y, x0, y0, x1, y1)."""
    parent = list(range(W * H))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    for y in range(H):
        for x in range(W):
            i = y * W + x
            if not flags[i]:
                continue
            if x and flags[i - 1]:
                union(i, i - 1)
            if y and flags[i - W]:
                union(i, i - W)
    labels = [0] * (W * H)
    agg = {}
    for i in range(W * H):
        if not flags[i]:
            continue
        root = find(i)
        labels[i] = root
        a = agg.setdefault(root, [0, 0, 0, W, H, 0, 0])
        x, y = i % W, i // W
        a[0] += 1
        a[1] += x
        a[2] += y
        a[3] = min(a[3], x)
        a[4] = min(a[4], y)
        a[5] = max(a[5], x)
        a[6] = max(a[6], y)
    return labels, agg


def is_tip(stats, body_px, H):
    """An antenna ball, not the body and not the yellow under the stripe.

    Measured on the master: the balls are 117x117 and 95x96, at 5% and 17%
    down; the under-stripe piece is 476x201 at 95%. Size alone cannot split
    them - the balls and that piece are the same order of magnitude - so
    this wants all three of small, square-ish and high."""
    n, sx, sy, x0, y0, x1, y1 = stats
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    return (0.005 * body_px < n < 0.05 * body_px
            and 0.7 < w / h < 1.4
            and (sy / n) / H < 0.35)


def segment(im):
    W, H = im.size
    px = im.load()
    yellow = [False] * (W * H)
    info = {}
    for y in range(H):
        for x in range(W):
            r, g, b, a = px[x, y]
            if a < 40:
                continue
            lum, sat = classify(r, g, b)
            info[y * W + x] = (lum, sat, y / H)
            if sat > 0.55 and lum > 90:
                yellow[y * W + x] = True
    labels, agg = components(yellow, W, H)
    body_root = max(agg, key=lambda r: agg[r][0])
    body_px = agg[body_root][0]
    tips = {r for r, st in agg.items()
            if r != body_root and is_tip(st, body_px, H)}
    seg = {}
    for i, (lum, sat, fy) in info.items():
        if yellow[i]:
            seg[i] = 'tip' if labels[i] in tips else 'body'
        elif lum < 90:
            seg[i] = 'stalk' if fy < 0.42 else ('stripe' if fy > 0.62 else 'eye')
        else:
            seg[i] = 'wing'
    return seg, W, H


# region -> (how dark the ramp starts, how bright it ends)
RAMP = {'wing': (0.80, 1.10), 'tip': (0.55, 1.35), 'stripe': (0.45, 1.60)}


def tint(im, seg, W, H, wing, accent, stripe):
    target = {'wing': hex_rgb(wing), 'tip': hex_rgb(accent), 'stripe': hex_rgb(stripe)}
    px = im.load()
    out = im.copy()
    op = out.load()
    span = {}
    for i, k in seg.items():
        if k not in RAMP:
            continue
        lum, _ = classify(*px[i % W, i // W][:3])
        lo, hi = span.get(k, (999.0, -1.0))
        span[k] = (min(lo, lum), max(hi, lum))
    for i, k in seg.items():
        if k not in RAMP:
            continue
        x, y = i % W, i // W
        r, g, b, a = px[x, y]
        lum, _ = classify(r, g, b)
        lo, hi = span[k]
        t = 0.5 if hi <= lo else (lum - lo) / (hi - lo)
        f0, f1 = RAMP[k]
        f = f0 + (f1 - f0) * t
        tr, tg, tb = target[k]
        op[x, y] = (min(255, round(tr * f)), min(255, round(tg * f)),
                    min(255, round(tb * f)), a)
    return out


def square(im, size):
    pad = round(size * 0.055)
    inner = size - 2 * pad
    s = min(inner / im.width, inner / im.height)
    r = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    c = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    c.paste(r, ((size - r.width) // 2, (size - r.height) // 2), r)
    return c


def build_sheet(art):
    sheet = Image.new('RGBA', (CELL * len(FAMILY), CELL), (0, 0, 0, 0))
    for i, (name, *_rest) in enumerate(FAMILY):
        im = art[name].resize(ART, Image.LANCZOS)
        sheet.paste(im, (i * CELL + (CELL - ART[0]) // 2, TOP), im)
    with tempfile.TemporaryDirectory() as tmp:
        png, webp = os.path.join(tmp, 's.png'), os.path.join(tmp, 's.webp')
        sheet.save(png)
        subprocess.run(['cwebp', '-q', str(WEBP_Q), '-alpha_q', '100', '-m', '6',
                        '-quiet', png, '-o', webp], check=True)
        return open(webp, 'rb').read()


SHEET_RE = re.compile(r'(--bee-sheet:url\(")data:image/webp;base64,[A-Za-z0-9+/=]+("\))')


def patch_kits(sheet_bytes, check):
    """Embed the sheet, keep every cell position in step with the width, and
    add the CSS rule and grid card for any bee the kit does not yet show.

    Cell positions are a function of how many bees there are, so adding one
    silently shifts all of them - including the two merch mockups, which
    point at the HiveFront cell and are easy to forget. A new bee also
    needs a rule and a card, and there is nothing to rewrite for one that
    has never appeared: without the inserts below it would sit in the
    sprite, correctly tinted, and never be drawn."""
    b64 = base64.b64encode(sheet_bytes).decode('ascii')
    n = len(FAMILY)
    pos = {f[0]: i * 100 / (n - 1) for i, f in enumerate(FAMILY)}
    differs = []
    for rel in KITS:
        path = os.path.join(ROOT, rel)
        text = original = open(path, encoding='utf-8').read()
        text, hit = SHEET_RE.subn(
            lambda m: m.group(1) + 'data:image/webp;base64,' + b64 + m.group(2), text)
        if hit != 1:
            sys.exit(f'{rel}: expected 1 --bee-sheet, found {hit}')
        text = re.sub(r'background-size:\d+% 100%', f'background-size:{n * 100}% 100%', text)

        prev_rule = None
        for key, _w, accent, _st, mascot, _a, person, label in FAMILY:
            rule = f'.bee--{key} .pic{{background-position:{pos[key]:.4f}% 0}}'
            existing = re.search(r'\.bee--%s \.pic\{background-position:[0-9.]+%% 0\}' % key, text)
            if existing:
                text = text[:existing.start()] + rule + text[existing.end():]
            elif prev_rule and prev_rule in text:
                text = text.replace(prev_rule, prev_rule + '\n' + rule, 1)
            else:
                sys.exit(f'{rel}: nowhere to put the rule for {key}')
            prev_rule = rule

            if f'bee bee--{key}"' not in text:
                card = (f'<div class="bee bee--{key}"><span class="pic" role="img" '
                        f'aria-label="{person}, the {label} bee"></span>'
                        f'<span class="n">{person}</span><span class="p">{label}</span>'
                        f'<span class="h"><span class="dot" style="background:{accent}"></span>'
                        f'<button class="cp" data-copy="{accent}">{accent}</button></span>'
                        f'<div class="dl-row" style="margin-top:2px">'
                        f'<a class="dl" href="mascots/{mascot}.png" download>PNG</a></div></div>')
                house = f'<div class="bee bee--{FAMILY[-1][0]}">'
                if key == FAMILY[-1][0] or house not in text:
                    sys.exit(f'{rel}: cannot place the card for {key}')
                text = text.replace(house, card + house, 1)   # new products sit before the house bee

        text = re.sub(r'(\.wear \.art--(?:tee-mascot|hood-back)\{[^}]*background-position:)[0-9.]+%',
                      lambda m: m.group(1) + f'{pos[BUSINESS_CARD]:.4f}%', text)

        # the grid reads evenly at 3 across for 9 or 12, 4 for 8 or 16
        cols = 3 if n % 3 == 0 else 4
        text = re.sub(r'(\.bees\{display:grid;grid-template-columns:repeat\()\d+(,1fr\))',
                      lambda m: m.group(1) + str(cols) + m.group(2), text)

        orphans = sorted(set(re.findall(r'\.bee--([a-z]+) \.pic\{', text)) - set(pos))
        if orphans:
            # Inserting is safe; removing is not, so this reports rather than
            # guesses. A bee dropped from FAMILY leaves its rule and card
            # behind, and the card would draw whatever cell now sits at its
            # old position - a wrong bee, silently.
            print(f'  WARNING {rel}: {", ".join(orphans)} still in the kit but '
                  f'not in FAMILY; remove the rule and card by hand')

        if text != original:
            differs.append(rel)
            if not check:
                open(path, 'w', encoding='utf-8').write(text)
    return differs


def main():
    check = '--check' in sys.argv
    master = trimmed(Image.open(MASTER).convert('RGBA'))
    lifted, p, base = lift_wings(master)
    print(f'master {master.size}; wings {base:.0f} -> {WING_TARGET:.0f} '
          f'({WING_TARGET / 255 * 100:.0f}%) with exponent {p:.4f}')

    seg, W, H = segment(lifted)
    counts = {}
    for k in seg.values():
        counts[k] = counts.get(k, 0) + 1
    print('segments:', counts)

    art = {name: (lifted if wing is None else tint(lifted, seg, W, H, wing, accent, stripe))
           for name, wing, accent, stripe, _m, _a, _p, _l in FAMILY}

    sheet = build_sheet(art)
    print(f'sheet: {CELL * len(FAMILY)}x{CELL}, {len(sheet)} bytes')
    changed = patch_kits(sheet, check)

    written = []
    for name, _w, _ac, _st, mascot, agent, _p, _l in FAMILY:
        im = art[name]
        for rel in (f'public/brand/mascots/{mascot}.png',
                    f'assets/brand/mascots/{mascot}.png'):
            written.append((rel, square(im, MASCOT_PX)))
        written.append((f'public/agents/{agent}.png',
                        square(im, AGENT_SIZE.get(name, 256))))
    for rel in ('public/brand/business-card/bee-hivefront.png',
                'assets/brand/business-card/bee-hivefront.png'):
        written.append((rel, square(art[BUSINESS_CARD], 256)))

    diff = []
    for rel, im in written:
        path = os.path.join(ROOT, rel)
        buf = io.BytesIO()
        im.save(buf, format='PNG', optimize=True)
        new = buf.getvalue()
        old = open(path, 'rb').read() if os.path.exists(path) else None
        if old != new:
            diff.append(rel)
            if not check:
                open(path, 'wb').write(new)

    if check:
        stale = changed + diff
        print(f'\n--check: {len(stale)} file(s) would change'
              + (':\n  ' + '\n  '.join(stale) if stale else ' - everything is current'))
        sys.exit(1 if stale else 0)
    print(f'\nwrote {len(written)} PNGs ({len(diff)} changed), '
          f'patched {len(changed)} kit file(s)')


if __name__ == '__main__':
    main()
