#!/usr/bin/env python3
"""Render the colour-system poster.

    python3 make-poster.py

A2-proportioned sheet showing the proposal: two bases every product shares
and one accent that changes, with each accent tuned per ground. The values
below are the proposal, NOT what tokens.css ships - the footer says so on
the sheet itself. When the proposal lands, these move into tokens.css and
this script reads them from there instead.

The mark comes from ../mark/, so a change to it reaches the poster by
re-running this rather than by editing a PNG.
"""
import os, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
BRAND = os.path.dirname(HERE)
MARK = os.path.join(BRAND, 'mark', 'veehive-mark.svg')
OUT = os.path.join(HERE, 'veehive-colour-poster.png')
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'

W, H = 1240, 1754                      # A4 at 150 dpi; the A2 ratio holds at any size

GROUND = '#0F1A20'                     # base 1, unchanged from tokens.css
PAPER, SAND, SAND_DEEP = '#F9F3EB', '#E7D8C5', '#C8B299'   # base 2, proposed
CLAY = '#9D8067'
SURF_NOW, SURF_NEW = '#111D29', '#1A2428'

# name, on-dark (>=4.6:1 on GROUND), on-light (>=4.6:1 on white/PAPER)
ACC = [('Mpliphi', '#608C70', '#2C573E'), ('SnapaPro', '#F03E38', '#DC2626'),
       ('HiveStudio', '#9363FF', '#7C3AED'), ('HiveLink', '#3D7BFF', '#2563EB'),
       ('HiveMind', '#FFB020', '#9F6B00'), ('HiveDocs', '#0D9488', '#008479'),
       ('HiveFront', '#EC4899', '#D52F85')]

FONTS = ("<link rel='preconnect' href='https://fonts.googleapis.com'>"
         "<link rel='preconnect' href='https://fonts.gstatic.com' crossorigin>"
         "<link href='https://fonts.googleapis.com/css2?"
         "family=Manrope:wght@500;800&family=IBM+Plex+Sans:wght@400;500"
         "&family=IBM+Plex+Mono:wght@500&display=swap' rel='stylesheet'>")

# The canvas is a fixed pixel box with overflow hidden, so anything too tall is
# cropped into the PNG silently. This paints a magenta bar across the top when
# that happens, which is impossible to miss when you open the file.
GUARD = ("<script>addEventListener('load',function(){setTimeout(function(){"
         "var b=document.body;"
         "if(b.scrollHeight>b.clientHeight+1||b.scrollWidth>b.clientWidth+1){"
         "var d=document.createElement('div');"
         "d.style.cssText='position:fixed;top:0;left:0;right:0;height:46px;"
         "background:#FF00AA;color:#fff;font:700 20px sans-serif;"
         "display:flex;align-items:center;justify-content:center;z-index:99';"
         "d.textContent='OVERFLOW \\u2014 content is being cropped';"
         "b.appendChild(d);}},400);});</script>")


def chips(index, label_colour, hex_colour):
    return ''.join(
        "<div class='ch'><span class='sw' style='background:%s'></span>"
        "<span class='nm' style='color:%s'>%s</span>"
        "<span class='hx' style='color:%s'>%s</span></div>"
        % (a[index], label_colour, a[0], hex_colour, a[index]) for a in ACC)


def css():
    return """
*{box-sizing:border-box;margin:0;padding:0}
body{width:%(W)dpx;height:%(H)dpx;overflow:hidden;background:%(G)s;
  font-family:'IBM Plex Sans',sans-serif;color:%(S)s;display:flex;flex-direction:column}
.pad{padding:0 92px}
.top{padding-top:86px;display:flex;align-items:flex-start;justify-content:space-between}
.top img{width:74px;height:auto;display:block}
.eye{font-family:'IBM Plex Mono',monospace;font-size:15px;letter-spacing:.22em;
  text-transform:uppercase;color:%(SD)s;text-align:right;line-height:1.9}
h1{font-family:'Manrope',sans-serif;font-weight:800;font-size:112px;line-height:.96;
  letter-spacing:-.035em;margin-top:70px;color:%(S)s;max-width:15ch}
h1 em{font-style:normal;color:%(SD)s}
.sub{margin-top:30px;font-size:21px;line-height:1.55;color:%(SD)s;max-width:40ch}
.row{display:flex;gap:14px;margin-top:54px}
.ch{flex:1 1 0;min-width:0}
.sw{display:block;height:76px;border-radius:9px}
.nm{display:block;margin-top:12px;font-size:14px;font-weight:500;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hx{display:block;margin-top:2px;font-family:'IBM Plex Mono',monospace;font-size:12px}
.lab2{margin-top:62px;font-family:'IBM Plex Mono',monospace;font-size:14px;
  letter-spacing:.2em;text-transform:uppercase;color:%(CL)s}
.surf{display:flex;gap:16px;margin-top:18px}
.sp{flex:1 1 0;min-width:0;border-radius:11px;padding:28px 30px 30px}
.sl{display:block;font-family:'IBM Plex Mono',monospace;font-size:13px;
  letter-spacing:.18em;text-transform:uppercase;color:%(SD)s}
.sh{display:block;margin-top:10px;font-family:'Manrope',sans-serif;
  font-weight:800;font-size:30px;letter-spacing:-.02em;color:%(S)s}
.sn{display:block;margin-top:9px;font-size:15px;line-height:1.5;color:%(SD)s}
.band{margin-top:auto;background:%(P)s;padding:62px 92px 54px}
.band .lab{font-family:'IBM Plex Mono',monospace;font-size:14px;letter-spacing:.2em;
  text-transform:uppercase;color:%(CL)s}
.band h2{font-family:'Manrope',sans-serif;font-weight:800;font-size:46px;
  letter-spacing:-.025em;color:%(G)s;margin-top:14px}
.band p{margin-top:12px;font-size:18px;line-height:1.6;color:#5A5048;max-width:52ch}
.foot{display:flex;justify-content:space-between;align-items:baseline;margin-top:50px;
  font-family:'IBM Plex Mono',monospace;font-size:14px;letter-spacing:.14em;
  text-transform:uppercase;color:%(CL)s}
""" % dict(W=W, H=H, G=GROUND, S=SAND, SD=SAND_DEEP, P=PAPER, CL=CLAY)


def body():
    return """
<div class='pad top'>
  <img src='file://%(MARK)s' alt=''>
  <div class='eye'>Veehive<br>Colour system<br>Proposal</div>
</div>
<div class='pad'>
  <h1>Two bases.<br>One <em>accent.</em></h1>
  <p class='sub'>The ground and the warm neutral never change. Only the accent
     does &mdash; one per product, tuned so it clears 4.6:1 on whichever ground
     it lands on.</p>
  <div class='row'>%(DARK)s</div>

  <p class='lab2'>And the surface underneath them</p>
  <div class='surf'>
    <div class='sp' style='background:%(SN)s'>
      <span class='sl'>Today</span><span class='sh'>%(SN)s</span>
      <span class='sn'>The blue ground again at 4%% &mdash; a shade of itself.</span>
    </div>
    <div class='sp' style='background:%(SW)s'>
      <span class='sl'>Proposed</span><span class='sh'>%(SW)s</span>
      <span class='sn'>Sand at 5%% over the same ground. A different temperature.</span>
    </div>
  </div>
</div>
<div class='band'>
  <p class='lab'>The same seven, on the light ground</p>
  <h2>Paper &amp; sand</h2>
  <p>The warm neutral is the base that was missing. Every surface in the kit
     today is the blue ground again at a lower alpha &mdash; two values, one
     temperature. This is the other half of the pair.</p>
  <div class='row'>%(LIGHT)s</div>
  <div class='foot'><span>veehive.ai/brand/</span><span>Not yet shipped</span></div>
</div>
""" % dict(MARK=MARK, SN=SURF_NOW, SW=SURF_NEW,
           DARK=chips(1, SAND, SAND_DEEP), LIGHT=chips(2, GROUND, '#7A6A57'))


def main():
    html = ("<!doctype html><meta charset='utf-8'>" + FONTS +
            "<style>" + css() + "</style>" + body() + GUARD)
    tmp = os.path.join(HERE, '_render.html')
    open(tmp, 'w').write(html)
    subprocess.run([CHROME, '--headless', '--disable-gpu', '--hide-scrollbars',
                    '--window-size=%d,%d' % (W, H), '--screenshot=' + OUT,
                    '--virtual-time-budget=8000', 'file://' + tmp],
                   capture_output=True)
    os.remove(tmp)
    print('%s  %d x %d  %d bytes' % (os.path.basename(OUT), W, H, os.path.getsize(OUT)))
    print('open it and look at it - a magenta bar across the top means it cropped')


if __name__ == '__main__':
    main()
