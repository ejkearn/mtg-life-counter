"""Mockups of ways to make a total's orientation obvious, on the 2-player portrait screen.

    python tools/mockup_orientation.py

Writes mockups/orientation-compare.png: the opponent (top, turned) at 14, you (bottom) at 20.
  A: seven-segment digits (now) + an underline on the player's side
  B: a 5x7 pixel font, whose digits look different upside down
  C: the pixel font + the underline
"""
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'mockups')
W, H, M = 480, 800, 10

SEGMENTS = {'0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd',
            '6': 'afgedc', '7': 'abc', '8': 'abcdefg', '9': 'abcdfg', '-': 'g'}

PIXEL = {
    '0': ['.###.', '#...#', '#..##', '#.#.#', '##..#', '#...#', '.###.'],
    '1': ['..#..', '.##..', '..#..', '..#..', '..#..', '..#..', '.###.'],
    '2': ['.###.', '#...#', '....#', '...#.', '..#..', '.#...', '#####'],
    '3': ['#####', '...#.', '..#..', '...#.', '....#', '#...#', '.###.'],
    '4': ['...#.', '..##.', '.#.#.', '#..#.', '#####', '...#.', '...#.'],
    '5': ['#####', '#....', '####.', '....#', '....#', '#...#', '.###.'],
    '6': ['..##.', '.#...', '#....', '####.', '#...#', '#...#', '.###.'],
    '7': ['#####', '....#', '...#.', '..#..', '.#...', '.#...', '.#...'],
    '8': ['.###.', '#...#', '#...#', '.###.', '#...#', '#...#', '.###.'],
    '9': ['.###.', '#...#', '#...#', '.####', '....#', '...#.', '.##..'],
    '-': ['.....', '.....', '.....', '#####', '.....', '.....', '.....'],
    '+': ['.....', '..#..', '..#..', '#####', '..#..', '..#..', '.....'],
}


def fill(d, x, y, w, h):
    d.rectangle([x, y, x + w - 1, y + h - 1], fill=0)


def seg(s, x, y, w, h, t):
    half = h // 2
    return {'a': (x, y, w, t), 'b': (x + w - t, y, t, half + t // 2),
            'c': (x + w - t, y + half - t // 2, t, h - half + t // 2), 'd': (x, y + h - t, w, t),
            'e': (x, y + half - t // 2, t, h - half + t // 2), 'f': (x, y, t, half + t // 2),
            'g': (x, y + half - t // 2, w, t)}[s]


def seven_string(d, s, box, h):
    """Seven-segment string centred in box; returns the drawn (x, y, w, h)."""
    w, gap, t = h // 2, h * 15 // 100, max(6, h // 9)
    bx, by, bw, bh = box
    total = len(s) * w + (len(s) - 1) * gap
    x0, y0 = bx + (bw - total) // 2, by + (bh - h) // 2
    x = x0
    for ch in s:
        if ch == '+':
            fill(d, x, y0 + h // 2 - t // 2, w, t)
            fill(d, x + (w - t) // 2, y0 + h // 2 - w // 2, t, w)
        else:
            for sg in SEGMENTS[ch]:
                fill(d, *seg(sg, x, y0, w, h, t))
        x += w + gap
    return x0, y0, total, h, t


def seven_fit(n, box):
    return min(180, box[3] - 20, (box[2] - 10) * 20 // (n * 10 + (n - 1) * 3))


def pixel_string(d, s, box, px):
    """5x7 pixel-font string centred in box, `px` per pixel; returns the drawn (x, y, w, h)."""
    cw, gap = 5 * px, px
    bx, by, bw, bh = box
    total = len(s) * cw + (len(s) - 1) * gap
    x0, y0 = bx + (bw - total) // 2, by + (bh - 7 * px) // 2
    for i, ch in enumerate(s):
        for r, row in enumerate(PIXEL[ch]):
            for c, on in enumerate(row):
                if on == '#':
                    fill(d, x0 + i * (cw + gap) + c * px, y0 + r * px, px, px)
    return x0, y0, total, 7 * px, px


def pixel_fit(n, box):
    return min(26, (box[3] - 20) // 7, (box[2] - 10) // (n * 6 - 1))


def frame(d, r):
    x, y, w, h = r
    d.rectangle([x, y, x + w - 1, y + h - 1], outline=0, width=3)


def sign(d, r, plus):
    n, t = 44, 10
    cx, cy = r[0] + r[2] // 2, r[1] + r[3] // 2
    fill(d, cx - n // 2, cy - t // 2, n, t)
    if plus:
        fill(d, cx - t // 2, cy - n // 2, t, n)


def player(life, font, underline):
    w, h = W, (H - 80) // 2
    im = Image.new('L', (w, h), 255)
    d = ImageDraw.Draw(im)
    cw, bh = 110, (h - 3 * M) // 2
    m5, m1 = (M, M, cw, bh), (M, 2 * M + bh, cw, bh)
    p5, p1 = (w - M - cw, M, cw, bh), (w - M - cw, 2 * M + bh, cw, bh)
    num = (M + cw + 10, M, w - 2 * (M + cw + 10), h - 2 * M)
    for r in (m5, m1, p5, p1):
        frame(d, r)
    sign(d, m1, False)
    sign(d, p1, True)
    s = str(life)
    if font == 'seven':
        seven_string(d, '-5', m5, 56)
        seven_string(d, '+5', p5, 56)
        h_num = seven_fit(len(s), num)
        if underline:   # make room for the bar under the digits
            h_num = min(h_num, num[3] - 60)
        x, y, tw, th, t = seven_string(d, s, (num[0], num[1] - (20 if underline else 0), num[2], num[3]), h_num)
    else:
        pixel_string(d, '-5', m5, 9)
        pixel_string(d, '+5', p5, 9)
        px = pixel_fit(len(s), num)
        if underline:
            px = min(px, (num[3] - 60) // 7)
        x, y, tw, th, t = pixel_string(d, s, (num[0], num[1] - (20 if underline else 0), num[2], num[3]), px)
    if underline:
        fill(d, x, y + th + max(14, t), tw, max(8, t))
    return im


def screen(font, underline):
    s = Image.new('L', (W, H), 255)
    d = ImageDraw.Draw(s)
    hh = (H - 80) // 2
    s.paste(player(14, font, underline).rotate(180), (0, 0))
    s.paste(player(20, font, underline), (0, H - hh))
    d.line([0, hh + 5, W, hh + 5], fill=0)
    d.line([0, hh + 75, W, hh + 75], fill=0)
    f = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 22)
    for x, label in ((30, 'Reset'), (W - 220, 'Options')):
        frame(d, (x, hh + 10, 190, 60))
        l, t, r, b = f.getbbox(label)
        d.text((x + (190 - (r - l)) // 2 - l, hh + 10 + (60 - (b - t)) // 2 - t), label, font=f, fill=0)
    return s


def main():
    os.makedirs(OUT, exist_ok=True)
    variants = [('A: seven-segment + underline', 'seven', True),
                ('B: pixel font', 'pixel', False),
                ('C: pixel font + underline', 'pixel', True)]
    title = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 26)
    out = Image.new('L', (len(variants) * (W + 40), H + 90), 255)
    d = ImageDraw.Draw(out)
    for i, (name, font, underline) in enumerate(variants):
        x = i * (W + 40) + 20
        d.text((x, 15), name, font=title, fill=0)
        out.paste(screen(font, underline), (x, 60))
        d.rectangle([x - 1, 59, x + W, 60 + H], outline=0, width=1)
    path = os.path.join(OUT, 'orientation-compare.png')
    out.save(path)
    print('wrote', path)


if __name__ == '__main__':
    main()
