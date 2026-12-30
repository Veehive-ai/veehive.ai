#!/usr/bin/env python3
"""Derive a product favicon from the kit's own mark paths.

    python3 make-favicon.py hivecouncil '#C2410C' '#9A3412'

The kit's rule is that every product favicon is the same mark in one colour,
"built from identical paths. Nothing else changes between them." That only
holds if the paths are copied rather than redrawn, so this reads them out of
an existing favicon and swaps the gradient stops. A mark re-exported by hand
looks right at 32px and drifts from the set the moment the master changes.

Writes the SVG plus 32 / 64 / 192 px PNGs, transparent, next to this file.
Copy them into public/brand/favicons/ to publish.
"""
import os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))   # the repo root
SOURCE = os.path.join(ROOT, 'public', 'brand', 'favicons',
                      'favicon-hivedocs.svg')          # any product; paths are identical
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
SIZES = (32, 64, 192)


def build(light, dark):
    """The source favicon with both gradient stops replaced."""
    s = open(SOURCE, encoding='utf-8').read()
    # the two patterns are disjoint: an offset stop carries offset="1" before
    # stop-color, so the first regex cannot reach it
    s = re.sub(r'(<stop stop-color=")#[0-9A-Fa-f]{6}(")', r'\g<1>%s\g<2>' % light, s)
    s = re.sub(r'(<stop offset="1" stop-color=")#[0-9A-Fa-f]{6}(")',
               r'\g<1>%s\g<2>' % dark, s)
    return s


def shot(src, out, size):
    html = ("<!doctype html><meta charset='utf-8'><style>*{margin:0;padding:0}"
            "html,body{width:%dpx;height:%dpx;overflow:hidden}"
            "img{width:100%%;height:100%%;display:block}</style>"
            "<img src='file://%s' alt=''>" % (size, size, src))
    tmp = os.path.join(HERE, '_render.html')
    open(tmp, 'w').write(html)
    subprocess.run([CHROME, '--headless', '--disable-gpu', '--hide-scrollbars',
                    '--default-background-color=00000000',
                    '--window-size=%d,%d' % (size, size), '--screenshot=' + out,
                    '--virtual-time-budget=4000', 'file://' + tmp],
                   capture_output=True)
    os.remove(tmp)


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    name, light, dark = sys.argv[1], sys.argv[2].upper(), sys.argv[3].upper()
    svg = os.path.join(HERE, 'favicon-%s.svg' % name)
    open(svg, 'w', encoding='utf-8').write(build(light, dark))
    print('favicon-%s.svg' % name)
    for n in SIZES:
        out = os.path.join(HERE, 'favicon-%s-%d.png' % (name, n))
        shot(svg, out, n)
        print('favicon-%s-%d.png  %d bytes' % (name, n, os.path.getsize(out)))


if __name__ == '__main__':
    main()
