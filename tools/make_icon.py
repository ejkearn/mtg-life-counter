"""Draw apps/lifecounter/icon.png: "XT" over "MTG", black on white, 96x96, 1 bit.

    python tools/make_icon.py
"""
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'apps', 'lifecounter', 'icon.png')
FONT = 'C:/Windows/Fonts/arialbd.ttf'
S = 96


def fit_font(text, max_w, max_h):
    """The largest font size at which text fits max_w x max_h."""
    size = 8
    while True:
        f = ImageFont.truetype(FONT, size + 1)
        l, t, r, b = f.getbbox(text)
        if r - l > max_w or b - t > max_h:
            return ImageFont.truetype(FONT, size)
        size += 1


def centred(d, text, font, cy):
    l, t, r, b = font.getbbox(text)
    d.text(((S - (r - l)) / 2 - l, cy - (b - t) / 2 - t), text, font=font, fill=0)


def main():
    im = Image.new('L', (S, S), 255)
    d = ImageDraw.Draw(im)
    centred(d, 'XT', fit_font('XT', 76, 42), 26)
    d.rectangle([12, 50, S - 13, 52], fill=0)
    centred(d, 'MTG', fit_font('MTG', 80, 28), 73)
    im.point(lambda v: 0 if v < 128 else 255).convert('1').save(OUT)
    print('wrote', OUT)


if __name__ == '__main__':
    main()
