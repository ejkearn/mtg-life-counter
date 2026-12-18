"""Offline tests for apps/lifecounter/index.lua, run with lupa (Lua 5.5).

    python tests/test_lifecounter.py [--png OUT_DIR]

A fake host (ctx, g) records draw commands; taps are sent through on_input like the device does.
ctx.screen:set_orientation swaps the fake screen's width and height, as the device's host does.
With --png each layout is drawn to an image in OUT_DIR for a visual check.
"""
import os, sys

from lupa import LuaRuntime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'apps', 'lifecounter', 'index.lua')

HOST = r'''
__TEST = {}
storage = {}
dialog_answer = true
cmds = {}
local function font(lh) return { line_height = lh, measure = function(self, s) return #s * 14 end } end
ctx = {
  fonts = { small = font(20), medium = font(24), large = font(30) },
  screen = { width = 480, height = 800, orientation = 'portrait' },
  storage = {
    write = function(self, name, data) storage[name] = data end,
    read = function(self, name) return storage[name] end,
  },
  dialog = {
    confirm = function(self, opts, fn) fn(ctx, dialog_answer) end,
  },
  invalidate = function(self) end,
}
function ctx.screen:set_orientation(o)
  self.orientation = o
  if o == 'landscape' then self.width, self.height = 800, 480 else self.width, self.height = 480, 800 end
end
g = {
  clear = function(self) cmds = {} end,
  rect = function(self, x, y, w, h, o) cmds[#cmds + 1] = { 'rect', x, y, w, h, o and o.fill or false, o and o.line_width or 1 } end,
  line = function(self, x1, y1, x2, y2) cmds[#cmds + 1] = { 'line', x1, y1, x2, y2 } end,
  text = function(self, x, y, s) cmds[#cmds + 1] = { 'text', x, y, s } end,
}
function tap(x, y) return on_input(ctx, { type = 'pointer', phase = 'up', gesture = 'tap', x = x, y = y }) end
function key(k, phase, t) return on_input(ctx, { type = 'key', key = k, phase = phase, time_ms = t }) end
'''


def fresh(saved=None):
    lua = LuaRuntime()
    lua.execute(HOST)
    lua.execute(open(APP, encoding='utf-8').read())
    if saved is not None:
        lua.globals().storage['life.txt'] = saved
    lua.globals().on_load(lua.globals().ctx)
    return lua


def screen(lua):
    s = lua.globals().ctx.screen
    return s.width, s.height


def life(lua):
    return tuple(lua.eval('{__TEST.api.life()}').values())


def opts(lua):
    return tuple(lua.eval('{__TEST.api.opts()}').values())


def page(lua):
    return lua.eval('__TEST.api.page()')


def rect_centre(r):
    return r.x + r.w // 2, r.y + r.h // 2


def button(lua, p, name):
    """Screen point at the centre of player p's button (p=2 turned when the opponent faces them)."""
    L = lua.eval('__TEST.api.layout()')
    x, y = rect_centre(L[p][name])
    if p == 2 and L.turned:
        w, h = screen(lua)
        x, y = w - x, h - y
    return x, y


def strip(lua, name):
    return rect_centre(lua.eval('__TEST.api.layout()')[name])


def option(lua, row, k):
    rows = lua.eval('{__TEST.api.options_layout()}')
    return rect_centre(rows[1][row].rects[k])


def done_button(lua):
    return rect_centre(lua.eval('{__TEST.api.options_layout()}')[2])


def draw(lua):
    lua.eval('on_draw(ctx, g)')
    return [tuple(c.values()) for c in lua.globals().cmds.values()]


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print('ok  ', msg)


def check_counter(lua, tag):
    """Every button changes the right player by the right step, and the screen draws cleanly."""
    G = lua.globals()
    w, h = screen(lua)
    lua.eval('__TEST.api.set(20, 20)')
    for p in (1, 2):
        for name, d in (('plus1', 1), ('plus5', 5), ('minus1', -1), ('minus5', -5)):
            before = life(lua)
            G.tap(*button(lua, p, name))
            after = life(lua)
            want = list(before); want[p - 1] += d
            check(after == tuple(want), '%s: player %d %s changes by %+d' % (tag, p, name, d))
    for p in (1, 2):
        G.tap(*button(lua, p, 'num'))
    check(life(lua) == (20, 20), '%s: tapping a number changes nothing' % tag)
    for a, b in ((20, 20), (-15, 120), (-150, 1000)):
        lua.eval('__TEST.api.set(%d, %d)' % (a, b))
        cmds = draw(lua)
        check(not any(c[0] == 'text' and 'ERR' in str(c[3]) for c in cmds), '%s: draws %d / %d without errors' % (tag, a, b))
        rects = [c for c in cmds if c[0] == 'rect']
        check(all(c[1] >= 0 and c[2] >= 0 and c[1] + c[3] <= w and c[2] + c[4] <= h for c in rects),
              '%s: everything on screen for %d / %d' % (tag, a, b))
        check(len(cmds) < 300, '%s: draw commands well under the ~1000 limit (%d)' % (tag, len(cmds)))
    lua.eval('__TEST.api.set(20, 20)')


def main():
    outdir = sys.argv[sys.argv.index('--png') + 1] if '--png' in sys.argv else None
    lua = fresh()
    G = lua.globals()
    check(life(lua) == (20, 20), 'both start at 20')
    check(opts(lua) == ('them', 'portrait'), 'defaults: opponent faces them, portrait')

    # portrait, opponent turned
    check_counter(lua, 'portrait/them')
    check(button(lua, 2, 'plus1')[0] < 240, "opponent's +1 sits on the screen's left (their right)")
    if outdir: render(draw(lua), screen(lua), os.path.join(outdir, 'portrait-them.png'))

    # negative life and side keys
    lua.eval('__TEST.api.set(2, 20)')
    G.tap(*button(lua, 1, 'minus5')); check(life(lua) == (-3, 20), 'life can go negative')
    G.key('up', 'down', 1000); G.key('up', 'up', 1050); G.key('up', 'down', 1100)
    check(life(lua) == (-2, 20), 'side key up: one change per press (release and repeat ignored)')
    G.key('down', 'down', 2000); check(life(lua) == (-3, 20), 'side key down takes one')
    check(G.key('back', 'up', 3000) is False, 'back on the counter is left to the host')

    # reset
    G.dialog_answer = False; G.tap(*strip(lua, 'reset'))
    check(life(lua) == (-3, 20), 'reset answered "no" keeps the totals')
    G.dialog_answer = True; G.tap(*strip(lua, 'reset'))
    check(life(lua) == (20, 20), 'reset answered "yes" sets both to 20')

    # options page
    G.tap(*strip(lua, 'options')); check(page(lua) == 'options', 'Options opens the options page')
    cmds = draw(lua)
    check(any(c[0] == 'text' and c[3] == 'Faces them' for c in cmds), 'options page draws its choices')
    G.key('up', 'down', 5000); check(life(lua) == (20, 20), 'side keys do nothing on the options page')
    G.key('back', 'down', 6000); G.key('back', 'up', 6100)
    check(page(lua) == 'counter', 'back closes the options page')

    G.tap(*strip(lua, 'options')); G.tap(*option(lua, 1, 2))
    check(opts(lua) == ('me', 'portrait'), "choosing Faces me sets the opponent's total upright")
    G.tap(*done_button(lua)); check(page(lua) == 'counter', 'Done returns to the counter')
    check_counter(lua, 'portrait/me')
    check(button(lua, 2, 'plus1')[0] > 240, "upright opponent's +1 sits on the screen's right")
    if outdir: render(draw(lua), screen(lua), os.path.join(outdir, 'portrait-me.png'))

    # landscape
    G.tap(*strip(lua, 'options')); G.tap(*option(lua, 2, 2))
    check(opts(lua) == ('me', 'landscape') and screen(lua) == (800, 480), 'choosing Landscape turns the screen')
    draw(lua)
    G.tap(*done_button(lua))
    check_counter(lua, 'landscape/me')
    if outdir: render(draw(lua), screen(lua), os.path.join(outdir, 'landscape-me.png'))
    G.tap(*strip(lua, 'options')); G.tap(*option(lua, 1, 1)); G.tap(*done_button(lua))
    check(opts(lua) == ('them', 'landscape'), 'landscape with the opponent facing them')
    check_counter(lua, 'landscape/them')
    if outdir: render(draw(lua), screen(lua), os.path.join(outdir, 'landscape-them.png'))
    if outdir:
        G.tap(*strip(lua, 'options'))
        render(draw(lua), screen(lua), os.path.join(outdir, 'options-landscape.png'))
        G.tap(*done_button(lua))

    # saving
    lua.eval('__TEST.api.set(-7, 33)'); G.tap(*button(lua, 1, 'plus1'))
    saved = G.storage['life.txt']
    lua2 = fresh(saved)
    check(life(lua2) == (-6, 33), 'totals are restored on load')
    check(opts(lua2) == ('them', 'landscape') and screen(lua2) == (800, 480), 'options are restored, landscape applied on load')

    G.tap(*strip(lua, 'options')); G.tap(*option(lua, 2, 1))
    check(screen(lua) == (480, 800), 'choosing Portrait turns the screen back')
    if outdir: render(draw(lua), screen(lua), os.path.join(outdir, 'options-portrait.png'))

    # no dialog on the host: tap twice
    G.tap(*done_button(lua))
    G.ctx.dialog = None; lua.eval('__TEST.api.set(5, 7)')
    G.tap(*strip(lua, 'reset')); check(life(lua) == (5, 7), 'without a dialog, the first reset tap only arms')
    G.tap(*strip(lua, 'reset')); check(life(lua) == (20, 20), 'without a dialog, the second reset tap resets')

    if outdir: print('wrote previews to', outdir)
    print('all tests passed')


def render(cmds, size, out):
    from PIL import Image, ImageDraw, ImageFont
    w, h = size
    im = Image.new('L', (w, h), 255)
    d = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype('arial.ttf', 22)
    except OSError:
        f = None
    for c in cmds:
        if c[0] == 'rect':
            _, x, y, rw, rh, fill, lw = c
            if fill:
                d.rectangle([x, y, x + rw - 1, y + rh - 1], fill=0)
            else:
                d.rectangle([x, y, x + rw - 1, y + rh - 1], outline=0, width=int(lw))
        elif c[0] == 'line':
            d.line(c[1:5], fill=0)
        elif c[0] == 'text':
            d.text((c[1], c[2]), str(c[3]), fill=0, font=f)
    im.save(out)


if __name__ == '__main__':
    main()
