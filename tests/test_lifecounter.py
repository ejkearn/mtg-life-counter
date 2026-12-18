"""Offline tests for apps/lifecounter/index.lua, run with lupa (Lua 5.5).

    python tests/test_lifecounter.py [--png OUT.png]

A fake host (ctx, g) records draw commands; taps are sent through on_input like the device does.
With --png the recorded screen is drawn to an image for a visual check.
"""
import os, sys

from lupa import LuaRuntime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'apps', 'lifecounter', 'index.lua')
W, H = 480, 800

HOST = r'''
__TEST = {}
storage = {}
dialog_answer = true
dialog_calls = 0
cmds = {}
local function font(lh) return { line_height = lh, measure = function(self, s) return #s * 14 end } end
ctx = {
  fonts = { small = font(20), medium = font(24), large = font(30) },
  storage = {
    write = function(self, name, data) storage[name] = data end,
    read = function(self, name) return storage[name] end,
  },
  dialog = {
    confirm = function(self, opts, fn) dialog_calls = dialog_calls + 1; fn(ctx, dialog_answer) end,
  },
  invalidate = function(self) end,
}
g = {
  clear = function(self) cmds = {} end,
  rect = function(self, x, y, w, h, o) cmds[#cmds + 1] = { 'rect', x, y, w, h, o and o.fill or false } end,
  line = function(self, x1, y1, x2, y2) cmds[#cmds + 1] = { 'line', x1, y1, x2, y2 } end,
  text = function(self, x, y, s) cmds[#cmds + 1] = { 'text', x, y, s } end,
}
function tap(x, y) return on_input(ctx, { type = 'pointer', phase = 'up', gesture = 'tap', x = x, y = y }) end
function key(k, phase, t) return on_input(ctx, { type = 'key', key = k, phase = phase, time_ms = t }) end
'''


def fresh():
    lua = LuaRuntime()
    lua.execute(HOST)
    lua.execute(open(APP, encoding='utf-8').read())
    lua.globals().on_load(lua.globals().ctx)
    return lua


def life(lua):
    return tuple(lua.eval('{__TEST.api.life()}').values())


def centre(lua, name, turned=False):
    r = lua.eval('__TEST.api.layout.' + name)
    x, y = r.x + r.w // 2, r.y + r.h // 2
    return (W - x, H - y) if turned else (x, y)


def draw(lua):
    lua.eval('on_draw(ctx, g)')
    return [tuple(c.values()) for c in lua.globals().cmds.values()]


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print('ok  ', msg)


def main():
    lua = fresh()
    G = lua.globals()
    check(life(lua) == (20, 20), 'both start at 20')

    G.tap(*centre(lua, 'plus')); check(life(lua) == (21, 20), 'my + adds one to me')
    G.tap(*centre(lua, 'minus')); G.tap(*centre(lua, 'minus'))
    check(life(lua) == (19, 20), 'my - takes one from me')

    G.tap(*centre(lua, 'plus', True)); check(life(lua) == (19, 21), "opponent's + (top left on screen) adds to them")
    check(centre(lua, 'plus', True)[0] < W // 2, "opponent's + sits on the screen's left (their right)")
    G.tap(*centre(lua, 'minus', True)); G.tap(*centre(lua, 'minus', True))
    check(life(lua) == (19, 19), "opponent's - takes from them")

    G.tap(*centre(lua, 'num')); G.tap(*centre(lua, 'num', True))
    check(life(lua) == (19, 19), 'tapping a number changes nothing')

    for _ in range(30):
        G.tap(*centre(lua, 'minus'))
    check(life(lua) == (-11, 19), 'life can go negative')
    cmds = draw(lua)
    check(all(c[0] != 'text' or 'ERR' not in str(c[3]) for c in cmds), 'draws -11 without errors')

    G.key('up', 'down', 1000); G.key('up', 'up', 1050); G.key('up', 'down', 1100)
    check(life(lua) == (-10, 19), 'side key up: one change per press (release and repeat ignored)')
    G.key('down', 'down', 2000); check(life(lua) == (-11, 19), 'side key down takes one')
    check(G.key('back', 'up', 3000) is False, 'back is left to the host')

    check('p1=-11' in G.storage['life.txt'] and 'p2=19' in G.storage['life.txt'], 'totals are saved')
    saved = G.storage['life.txt']
    lua2 = fresh(); lua2.globals().storage['life.txt'] = saved; lua2.globals().on_load(lua2.globals().ctx)
    check(life(lua2) == (-11, 19), 'totals are restored on load')

    G.dialog_answer = False; G.tap(*centre(lua, 'reset'))
    check(life(lua) == (-11, 19), 'reset answered "no" keeps the totals')
    G.dialog_answer = True; G.tap(*centre(lua, 'reset'))
    check(life(lua) == (20, 20), 'reset answered "yes" sets both to 20')

    # no dialog on the host: tap twice
    G.ctx.dialog = None; lua.eval('__TEST.api.set(5, 7)')
    G.tap(*centre(lua, 'reset')); check(life(lua) == (5, 7), 'without a dialog, the first reset tap only arms')
    G.tap(*centre(lua, 'reset')); check(life(lua) == (20, 20), 'without a dialog, the second reset tap resets')

    for a, b in ((20, 20), (-5, 120), (-150, 1000)):
        lua.eval('__TEST.api.set(%d, %d)' % (a, b))
        cmds = draw(lua)
        rects = [c for c in cmds if c[0] == 'rect']
        check(all(0 <= c[1] and 0 <= c[2] and c[1] + c[3] <= W and c[2] + c[4] <= H for c in rects),
              'everything on screen for %d / %d' % (a, b))
        num = lua.eval('__TEST.api.layout.num')
        filled = [c for c in rects if c[5]]
        mine = [c for c in filled if c[2] >= 440 and num.x <= c[1] and c[1] + c[3] <= num.x + num.w]
        check(len(mine) > 0, 'my number drawn inside its box for %d' % a)
        check(len(cmds) < 300, 'draw commands well under the ~1000 limit (%d)' % len(cmds))

    if '--png' in sys.argv:
        out = sys.argv[sys.argv.index('--png') + 1]
        lua.eval('__TEST.api.set(20, 20)')
        render(draw(lua), out)
        print('wrote', out)
    print('all tests passed')


def render(cmds, out):
    from PIL import Image, ImageDraw
    im = Image.new('L', (W, H), 255)
    d = ImageDraw.Draw(im)
    for c in cmds:
        if c[0] == 'rect':
            _, x, y, w, h, fill = c
            if fill:
                d.rectangle([x, y, x + w - 1, y + h - 1], fill=0)
            else:
                d.rectangle([x, y, x + w - 1, y + h - 1], outline=0, width=3)
        elif c[0] == 'line':
            d.line(c[1:5], fill=0)
        elif c[0] == 'text':
            d.text((c[1], c[2]), str(c[3]), fill=0)
    im.save(out)


if __name__ == '__main__':
    main()
