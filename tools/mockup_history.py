"""Mockup of the history view: each player's changes in their own area, facing them.

Compares small (3 px per font pixel) and tiny (2 px) text, with a smaller middle strip.

    python tools/mockup_history.py

Writes mockups/history-compare.png: 2 players (portrait) and 4 players (portrait, each player).
Each line is "change > total", newest first; the last line is the starting total.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mockup_orientation import PIXEL, fill, frame  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'mockups')
W, H, M = 480, 800, 10
GLYPHS = dict(PIXEL)
GLYPHS['>'] = ['#....', '.#...', '..#..', '...#.', '..#..', '.#...', '#....']


def text(d, s, x, y, px):
    for i, ch in enumerate(s):
        for r, row in enumerate(GLYPHS[ch]):
            for c, on in enumerate(row):
                if on == '#':
                    fill(d, x + i * 6 * px + c * px, y + r * px, px, px)


def width(s, px):
    return (len(s) * 6 - 1) * px


def history_area(w, h, start, changes, px):
    """One player's history, upright: newest first, then the starting total."""
    im = Image.new('L', (w, h), 255)
    d = ImageDraw.Draw(im)
    rows, total = [], start
    for c in changes:
        total += c
        rows.append(('%+d' % c, str(total)))
    rows.reverse()
    rows.append(('', str(start)))
    line = 9 * px + 4
    colw = width('+00', px)                   # right-aligned changes
    x_change = (w - (colw + width(' > ', px) + width('-00', px))) // 2
    y = M + 6
    for ch, tot in rows:
        if y + 7 * px > h - M:
            break
        if ch:
            text(d, ch, x_change + colw - width(ch, px), y, px)
            text(d, '>', x_change + colw + width(' ', px) + px, y, px)
        else:                                                # a rule above the starting total
            fill(d, x_change, y - 2 - px // 2, colw + width(' > ', px) + width('-00', px), max(2, px // 2))
            y += 4
        text(d, tot, x_change + colw + width(' > ', px), y, px)
        y += line
    return im


def place(screen, im, x, y, facing):
    if facing == 'top':
        im = im.rotate(180)
    elif facing == 'left':
        im = im.rotate(-90, expand=True)
    elif facing == 'right':
        im = im.rotate(90, expand=True)
    screen.paste(im, (x, y))


SH = 56          # the middle strip: smaller buttons than the counter's 80 px strip
BH = SH - 16     # button height


def strip(s, d, hh):
    f = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 19)
    d.line([0, hh + 3, W, hh + 3], fill=0)
    d.line([0, hh + SH - 3, W, hh + SH - 3], fill=0)
    bw = 120
    gap = (W - 3 * bw) // 4
    for i, (label, on) in enumerate((('Reset', False), ('History', True), ('Options', False))):
        x = gap + i * (bw + gap)
        y = hh + (SH - BH) // 2
        frame(d, (x, y, bw, BH))
        if on:
            frame(d, (x + 5, y + 5, bw - 10, BH - 10))
        l, t, r, b = f.getbbox(label)
        d.text((x + (bw - (r - l)) // 2 - l, y + (BH - (b - t)) // 2 - t), label, font=f, fill=0)


GAME = [-1, -2, 3, -5, -4, 2, -3, -1, 6, -2, -4, 1, -3, -2, 5, -1, -3, 2, -1, -2]


def lines_fit(h, px):
    return (h - 2 * M - 6 + 4) // (9 * px + 4)


def two_players(px):
    s = Image.new('L', (W, H), 255)
    d = ImageDraw.Draw(s)
    hh = (H - SH) // 2
    place(s, history_area(W, hh, 20, GAME[:9], px), 0, 0, 'top')
    place(s, history_area(W, hh, 20, GAME, px), 0, H - hh, 'bottom')
    strip(s, d, hh)
    return s, lines_fit(hh, px)


def four_players(px):
    s = Image.new('L', (W, H), 255)
    d = ImageDraw.Draw(s)
    hh = (H - SH) // 2
    w2 = W // 2
    place(s, history_area(hh, w2, 40, GAME[3:12], px), 0, 0, 'left')
    place(s, history_area(hh, w2, 40, GAME[5:], px), w2, 0, 'right')
    place(s, history_area(hh, w2, 40, GAME, px), 0, H - hh, 'left')
    place(s, history_area(hh, w2, 40, GAME[8:16], px), w2, H - hh, 'right')
    d.line([w2, 0, w2, hh], fill=0)
    d.line([w2, H - hh, w2, H], fill=0)
    strip(s, d, hh)
    return s, lines_fit(w2, px)


def main():
    os.makedirs(OUT, exist_ok=True)
    title = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 24)
    panels = [('2 players, small', two_players(3)), ('2 players, tiny', two_players(2)),
              ('4 players, small', four_players(3)), ('4 players, tiny', four_players(2))]
    out = Image.new('L', (len(panels) * (W + 40), H + 90), 255)
    d = ImageDraw.Draw(out)
    for i, (name, (im, n)) in enumerate(panels):
        x = i * (W + 40) + 20
        d.text((x, 15), '%s: %d lines' % (name, n), font=title, fill=0)
        out.paste(im, (x, 60))
        d.rectangle([x - 1, 59, x + W, 60 + H], outline=0, width=1)
        print(name, n, 'lines')
    path = os.path.join(OUT, 'history-compare.png')
    out.save(path)
    print('wrote', path)


if __name__ == '__main__':
    main()
