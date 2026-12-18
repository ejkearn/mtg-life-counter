"""Draw mockups of two 4-player layouts into mockups/ (480x800 portrait, as on the X4 Pro).

    python tools/mockup_4p.py

A: a 2x2 grid, two players on each long side; each total faces its player.
B: one player per edge: top and bottom on the short edges, left and right on the long edges.
Each player's area is drawn upright (as the app does), then turned to face its edge.
"""
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'mockups')
W, H = 480, 800
M = 10
FONT = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 22)
SEGMENTS = {'0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd',
            '6': 'afgedc', '7': 'abc', '8': 'abcdefg', '9': 'abcdfg', '-': 'g'}


def seg(s, x, y, w, h, t):
    half = h // 2
    return {'a': (x, y, w, t), 'b': (x + w - t, y, t, half + t // 2),
            'c': (x + w - t, y + half - t // 2, t, h - half + t // 2), 'd': (x, y + h - t, w, t),
            'e': (x, y + half - t // 2, t, h - half + t // 2), 'f': (x, y, t, half + t // 2),
            'g': (x, y + half - t // 2, w, t)}[s]


def fill(d, x, y, w, h):
    d.rectangle([x, y, x + w - 1, y + h - 1], fill=0)


def draw_string(d, s, box, h):
    w, gap, t = h // 2, h * 15 // 100, max(6, h // 9)
    bx, by, bw, bh = box
    x = bx + (bw - (len(s) * w + (len(s) - 1) * gap)) // 2
    y = by + (bh - h) // 2
    for ch in s:
        if ch == '+':
            fill(d, x, y + h // 2 - t // 2, w, t)
            fill(d, x + (w - t) // 2, y + h // 2 - w // 2, t, w)
        else:
            for sg in SEGMENTS[ch]:
                fill(d, *seg(sg, x, y, w, h, t))
        x += w + gap


def frame(d, r, lw=3):
    x, y, w, h = r
    d.rectangle([x, y, x + w - 1, y + h - 1], outline=0, width=lw)


def sign(d, r, plus, n=44, t=10):
    cx, cy = r[0] + r[2] // 2, r[1] + r[3] // 2
    fill(d, cx - n // 2, cy - t // 2, n, t)
    if plus:
        fill(d, cx - t // 2, cy - n // 2, t, n)


def player(w, h, life):
    """One player's area, upright: the same wide or tall layout as the 2-player app."""
    im = Image.new('L', (w, h), 255)
    d = ImageDraw.Draw(im)
    if w >= h:
        cw = min(110, w // 4)
        bh = (h - 3 * M) // 2
        r = {'m5': (M, M, cw, bh), 'm1': (M, 2 * M + bh, cw, bh),
             'p5': (w - M - cw, M, cw, bh), 'p1': (w - M - cw, 2 * M + bh, cw, bh)}
        num = (M + cw + 10, M, w - 2 * (M + cw + 10), h - 2 * M)
    else:
        bh = 140
        bw = (w - 5 * M) // 4
        by = h - M - bh
        r = {'m5': (M, by, bw, bh), 'm1': (2 * M + bw, by, bw, bh),
             'p1': (3 * M + 2 * bw, by, bw, bh), 'p5': (4 * M + 3 * bw, by, bw, bh)}
        num = (M, M, w - 2 * M, h - 3 * M - bh)
    for k in r.values():
        frame(d, k)
    sign(d, r['m1'], False, n=min(44, r['m1'][2] - 30), t=8)
    sign(d, r['p1'], True, n=min(44, r['p1'][2] - 30), t=8)
    lh = min(56, (r['p5'][2] - 20) * 20 // 23, r['p5'][3] - 20)
    draw_string(d, '-5', r['m5'], lh)
    draw_string(d, '+5', r['p5'], lh)
    s = str(life)
    n = len(s)
    dh = min(180, num[3] - 20, (num[2] - 10) * 20 // (n * 10 + (n - 1) * 3))
    draw_string(d, s, num, dh)
    return im


def place(screen, x, y, w, h, life, facing):
    """Draw a player into screen rect (x, y, w, h), facing 'bottom', 'top', 'left' or 'right'."""
    if facing in ('left', 'right'):
        im = player(h, w, life)                       # upright size is the rect turned
        im = im.rotate(-90 if facing == 'left' else 90, expand=True)
    else:
        im = player(w, h, life)
        if facing == 'top':
            im = im.rotate(180)
    screen.paste(im, (x, y))


def button(d, r, label):
    frame(d, r)
    l, t, rr, b = FONT.getbbox(label)
    d.text((r[0] + (r[2] - (rr - l)) // 2 - l, r[1] + (r[3] - (b - t)) // 2 - t), label, font=FONT, fill=0)


def layout_a():
    s = Image.new('L', (W, H), 255)
    d = ImageDraw.Draw(s)
    sh, hh = 80, (H - 80) // 2
    place(s, 0, 0, W // 2, hh, 20, 'left')
    place(s, W // 2, 0, W // 2, hh, 20, 'right')
    place(s, 0, hh + sh, W // 2, hh, 20, 'left')
    place(s, W // 2, hh + sh, W // 2, hh, 20, 'right')
    d.line([W // 2, 0, W // 2, hh], fill=0)
    d.line([W // 2, hh + sh, W // 2, H], fill=0)
    d.line([0, hh + 5, W, hh + 5], fill=0)
    d.line([0, hh + sh - 5, W, hh + sh - 5], fill=0)
    button(d, (30, hh + M, 190, sh - 2 * M), 'Reset')
    button(d, (W - 220, hh + M, 190, sh - 2 * M), 'Options')
    return s


def layout_b():
    s = Image.new('L', (W, H), 255)
    d = ImageDraw.Draw(s)
    eh = 220                                       # top and bottom players' height
    mh = H - 2 * eh                                # the middle band
    sw = 100                                       # the centre column for Reset / Options
    sidew = (W - sw) // 2
    place(s, 0, 0, W, eh, 20, 'top')
    place(s, 0, H - eh, W, eh, 20, 'bottom')
    place(s, 0, eh, sidew, mh, 20, 'left')
    place(s, W - sidew, eh, sidew, mh, 20, 'right')
    d.line([0, eh, W, eh], fill=0)
    d.line([0, H - eh, W, H - eh], fill=0)
    d.line([sidew, eh, sidew, H - eh], fill=0)
    d.line([W - sidew, eh, W - sidew, H - eh], fill=0)
    cx = sidew + 5
    button(d, (cx, eh + mh // 2 - 90, sw - 10, 80), 'Reset')
    f = FONT
    button(d, (cx, eh + mh // 2 + 10, sw - 10, 80), 'Opts')
    return s


def labelled(im, title):
    out = Image.new('L', (W + 40, H + 90), 255)
    d = ImageDraw.Draw(out)
    d.text((20, 15), title, font=ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 26), fill=0)
    out.paste(im, (20, 60))
    d.rectangle([19, 59, 20 + W, 60 + H], outline=0, width=1)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    a, b = layout_a(), layout_b()
    a.save(os.path.join(OUT, '4player-A-grid.png'))
    b.save(os.path.join(OUT, '4player-B-edges.png'))
    la, lb = labelled(a, 'A: 2x2, two per long side'), labelled(b, 'B: one player per edge')
    both = Image.new('L', (la.width * 2, la.height), 255)
    both.paste(la, (0, 0))
    both.paste(lb, (la.width, 0))
    both.save(os.path.join(OUT, '4player-compare.png'))
    print('wrote', OUT)


if __name__ == '__main__':
    main()
