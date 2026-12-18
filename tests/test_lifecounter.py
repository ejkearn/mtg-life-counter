"""Offline tests for apps/lifecounter/index.lua, run with lupa (Lua 5.5).

    python tests/test_lifecounter.py [--png OUT_DIR]

A fake host (ctx, g) records draw commands; taps are sent through on_input like the device does.
ctx.screen:set_orientation swaps the fake screen's width and height, as the device's host does.
With --png every layout is drawn to an image in OUT_DIR for a visual check.
"""
import itertools, os, sys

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
  circle = function(self, x, y, r) cmds[#cmds + 1] = { 'circle', x, y, r } end,
  text = function(self, x, y, s) cmds[#cmds + 1] = { 'text', x, y, s } end,
}
function tap(x, y, t) return on_input(ctx, { type = 'pointer', phase = 'up', gesture = 'tap', x = x, y = y, time_ms = t }) end
function key(k, phase, t) return on_input(ctx, { type = 'key', key = k, phase = phase, time_ms = t }) end
'''

CHOICES = {'players': [2, 4], 'start': [20, 25, 30, 40], 'face': ['them', 'me'],
           'screen': ['portrait', 'landscape']}
BUTTONS = (('plus1', 1), ('plus5', 5), ('minus1', -1), ('minus5', -5))
HISTORY_SHOTS = {}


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


def life(lua, n=4):
    return tuple(lua.eval('{__TEST.api.life()}').values())[:n]


def opt(lua, key):
    return lua.eval('__TEST.api.opts()')[key]


def page(lua):
    return lua.eval('__TEST.api.page()')


def setlife(lua, *v):
    lua.eval('__TEST.api.set(%s)' % ', '.join(str(x) for x in v))


def centre(r):
    return r.x + r.w // 2, r.y + r.h // 2


def point(lua, p, name):
    return tuple(lua.eval('{__TEST.api.point(%d, "%s")}' % (p, name)).values())


def strip(lua, name):
    return centre(lua.eval('__TEST.api.layout()')[name])


def choose(lua, key, value):
    """Open Options, tap the choice, tap Done."""
    G = lua.globals()
    G.tap(*strip(lua, 'options'))
    rows = lua.eval('{__TEST.api.options_layout()}')
    i = lua.eval('__TEST.api.option_index("%s")' % key)
    G.tap(*centre(rows[1][i].rects[CHOICES[key].index(value) + 1]))
    G.tap(*centre(lua.eval('{__TEST.api.options_layout()}')[2]))   # Done moves when the screen turns
    assert page(lua) == 'counter'


def hist(lua, p):
    h, b = lua.eval('{__TEST.api.hist(%d)}' % p).values()
    return h, b


def fill_history(lua, n_players):
    """30 entries per player with 3-digit totals: the heaviest history screen."""
    G = lua.globals()
    G.dialog_answer = True
    G.tap(*strip(lua, 'reset'))
    t = 100000
    for k in range(30):
        for p in range(1, n_players + 1):
            for _ in range(3):
                G.tap(*point(lua, p, 'plus5'), t); t += 100      # +15 per entry
            t += 5000


def draw(lua):
    lua.eval('on_draw(ctx, g)')
    return [tuple(c.values()) for c in lua.globals().cmds.values()]


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print('ok  ', msg)


def facing_of(lua, p):
    return lua.eval('__TEST.api.layout().areas[%d].facing' % p)


def check_facing(lua, p, facing, tag):
    """Independent of the app's turning code: a player's +1 must be on their right of their -1.
    Facing the bottom, 'right' is +x on screen; the top, -x; the left edge, +y; the right edge, -y."""
    m1, p1 = point(lua, p, 'minus1'), point(lua, p, 'plus1')
    right = {'bottom': (1, 0), 'top': (-1, 0), 'left': (0, 1), 'right': (0, -1)}[facing]
    d = (p1[0] - m1[0], p1[1] - m1[1])
    along = d[0] * right[0] + d[1] * right[1]
    across = d[0] * right[1] - d[1] * right[0]
    check(along > 0 and across == 0, "%s: player %d's +1 is on their right of -1 (facing %s)" % (tag, p, facing))


def check_layout(lua, tag):
    G = lua.globals()
    w, h = screen(lua)
    n = opt(lua, 'players')
    areas = lua.eval('__TEST.api.layout().areas')
    check(len(areas) == n, '%s: %d player areas' % (tag, n))
    for p in range(1, n + 1):
        a = areas[p]
        check(a.x >= 0 and a.y >= 0 and a.x + a.w <= w and a.y + a.h <= h, '%s: area %d on screen' % (tag, p))
        for q in range(p + 1, n + 1):
            b = areas[q]
            check(a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y,
                  '%s: areas %d and %d do not overlap' % (tag, p, q))
        check_facing(lua, p, facing_of(lua, p), tag)
    # each button changes only its own player, by its step
    start = opt(lua, 'start')
    setlife(lua, *[start] * 4)
    for p in range(1, n + 1):
        for name, d in BUTTONS:
            before = life(lua)
            G.tap(*point(lua, p, name))
            want = list(before); want[p - 1] += d
            check(life(lua) == tuple(want), '%s: player %d %s changes by %+d' % (tag, p, name, d))
        G.tap(*point(lua, p, 'num'))
    check(life(lua) == (start,) * 4, '%s: tapping numbers changes nothing' % tag)
    # drawing
    for vals in ((start,) * 4, (-15, 120, 7, -3), (-150, 1000, -99, 999)):
        setlife(lua, *vals)
        cmds = draw(lua)
        check(not any(c[0] == 'text' and 'ERR' in str(c[3]) for c in cmds), '%s: draws %s without errors' % (tag, vals))
        rects = [c for c in cmds if c[0] == 'rect']
        check(all(c[1] >= 0 and c[2] >= 0 and c[1] + c[3] <= w and c[2] + c[4] <= h for c in rects),
              '%s: everything on screen for %s' % (tag, vals))
        check(len(cmds) < 500, '%s: draw commands well under the ~1000 limit (%d)' % (tag, len(cmds)))
    # the history page, as full as it gets
    fill_history(lua, n)
    G.tap(*strip(lua, 'history')); check(page(lua) == 'history', '%s: History opens the history page' % tag)
    before = life(lua)
    for p in range(1, n + 1):
        G.tap(*point(lua, p, 'plus1'))
    check(life(lua) == before, '%s: buttons do nothing on the history page' % tag)
    cmds = draw(lua)
    check(not any(c[0] == 'text' and 'ERR' in str(c[3]) for c in cmds), '%s: history draws without errors' % tag)
    rects = [c for c in cmds if c[0] == 'rect']
    check(all(c[1] >= 0 and c[2] >= 0 and c[1] + c[3] <= w and c[2] + c[4] <= h for c in rects),
          '%s: history on screen' % tag)
    check(len(cmds) < 1000, '%s: full history within the ~1000 draw limit (%d)' % (tag, len(cmds)))
    HISTORY_SHOTS[tag] = cmds
    G.tap(*strip(lua, 'history')); check(page(lua) == 'counter', '%s: History again closes it' % tag)
    G.tap(*strip(lua, 'reset'))
    setlife(lua, *[start] * 4)


def main():
    outdir = sys.argv[sys.argv.index('--png') + 1] if '--png' in sys.argv else None
    lua = fresh()
    G = lua.globals()
    check(life(lua) == (20, 20, 20, 20), 'everyone starts at 20')
    check((opt(lua, 'players'), opt(lua, 'face'), opt(lua, 'screen')) == (2, 'them', 'portrait'),
          'defaults: 2 players, totals face each player, portrait')

    # every layout
    for players, face, scr in itertools.product((2, 4), ('them', 'me'), ('portrait', 'landscape')):
        choose(lua, 'players', players); choose(lua, 'face', face); choose(lua, 'screen', scr)
        check(screen(lua) == ((480, 800) if scr == 'portrait' else (800, 480)), 'screen turned to ' + scr)
        tag = '%dp/%s/%s' % (players, face, scr)
        check_layout(lua, tag)
        if outdir:
            setlife(lua, 20, 20, 20, 20)
            render(draw(lua), screen(lua), os.path.join(outdir, '%dp-%s-%s.png' % (players, face, scr)))
            render(HISTORY_SHOTS[tag], screen(lua), os.path.join(outdir, 'hist-%dp-%s-%s.png' % (players, face, scr)))

    # who faces where
    choose(lua, 'screen', 'portrait'); choose(lua, 'face', 'them')
    choose(lua, 'players', 2)
    check([facing_of(lua, p) for p in (1, 2)] == ['bottom', 'top'], '2p portrait: opponent turned to the top')
    choose(lua, 'players', 4)
    check([facing_of(lua, p) for p in (1, 2, 3, 4)] == ['left', 'right', 'right', 'left'],
          '4p portrait: two players at each long side')
    choose(lua, 'screen', 'landscape')
    check([facing_of(lua, p) for p in (1, 2, 3, 4)] == ['bottom', 'bottom', 'top', 'top'],
          '4p landscape: two players at each long side')
    choose(lua, 'face', 'me')
    check(all(facing_of(lua, p) == 'bottom' for p in (1, 2, 3, 4)), '4p same way: all upright')
    choose(lua, 'screen', 'portrait'); choose(lua, 'face', 'them')

    # negative life and side keys (player 1)
    setlife(lua, 2, 20, 20, 20)
    G.tap(*point(lua, 1, 'minus5')); check(life(lua) == (-3, 20, 20, 20), 'life can go negative')
    G.key('up', 'down', 1000); G.key('up', 'up', 1050); G.key('up', 'down', 1100)
    check(life(lua)[0] == -2, 'side key up: one change per press (release and repeat ignored)')
    G.key('down', 'down', 2000); check(life(lua)[0] == -3, 'side key down takes one')
    check(G.key('back', 'up', 3000) is False, 'back on the counter is left to the host')

    # reset
    setlife(lua, 1, 2, 3, 4)
    G.dialog_answer = False; G.tap(*strip(lua, 'reset'))
    check(life(lua) == (1, 2, 3, 4), 'reset answered "no" keeps the totals')
    G.dialog_answer = True; G.tap(*strip(lua, 'reset'))
    check(life(lua) == (20, 20, 20, 20), 'reset answered "yes" sets all four to 20')

    # options page
    G.tap(*strip(lua, 'options')); check(page(lua) == 'options', 'Options opens the options page')
    cmds = draw(lua)
    check(any(c[0] == 'text' and c[3] == '4 players' for c in cmds), 'options page draws its choices')
    if outdir:
        render(cmds, screen(lua), os.path.join(outdir, 'options-portrait.png'))
    G.key('up', 'down', 5000); check(life(lua)[0] == 20, 'side keys do nothing on the options page')
    G.key('back', 'down', 6000); G.key('back', 'up', 6100)
    check(page(lua) == 'counter', 'back closes the options page')
    choose(lua, 'screen', 'landscape')
    G.tap(*strip(lua, 'options'))
    rows, done = lua.eval('{__TEST.api.options_layout()}').values()
    last = rows[len(rows)].rects
    check(all(last[k].y + last[k].h <= 480 for k in last), 'every option fits on the landscape screen')
    if outdir:
        render(draw(lua), screen(lua), os.path.join(outdir, 'options-landscape.png'))
    G.tap(*centre(done))
    choose(lua, 'screen', 'portrait')

    # starting life
    choose(lua, 'start', 40)
    check(life(lua) == (40,) * 4, 'Starting life 40 applies at once while every total is unchanged')
    G.tap(*point(lua, 3, 'minus5'))
    choose(lua, 'start', 20)
    check(opt(lua, 'start') == 20 and life(lua) == (40, 40, 35, 40), 'Starting life during a game keeps the totals')
    G.tap(*strip(lua, 'reset'))
    check(life(lua) == (20,) * 4, 'Reset uses the new starting life')
    choose(lua, 'start', 30)
    check(life(lua) == (30,) * 4, 'Starting life 30')

    # saving
    choose(lua, 'screen', 'landscape')
    setlife(lua, -7, 33, 12, 5); G.tap(*point(lua, 1, 'plus1'))
    lua2 = fresh(G.storage['life.txt'])
    check(life(lua2) == (-6, 33, 12, 5), 'totals are restored on load')
    check((opt(lua2, 'players'), opt(lua2, 'start'), opt(lua2, 'face'), opt(lua2, 'screen')) == (4, 30, 'them', 'landscape'),
          'options are restored')
    check(screen(lua2) == (800, 480), 'landscape is applied on load')
    old = 'p1=3\np2=19\nstart=40\nface=me\nscreen=portrait\n'
    lua3 = fresh(old)
    check(life(lua3, 2) == (3, 19) and opt(lua3, 'players') == 2 and opt(lua3, 'face') == 'me' and opt(lua3, 'start') == 40,
          'a save file from the 2-player version still loads')

    # changing the number of players starts a new game
    choose(lua, 'players', 2); choose(lua, 'start', 25)
    G.tap(*point(lua, 1, 'minus5'), 1); G.tap(*point(lua, 2, 'plus1'), 5000)
    choose(lua, 'players', 4)
    check(life(lua) == (25,) * 4 and hist(lua, 1) == ('', 25) and hist(lua, 2) == ('', 25),
          'switching to 4 players resets every total and clears the history')
    G.tap(*point(lua, 3, 'minus1'), 1)
    choose(lua, 'players', 4)
    check(life(lua)[2] == 24, 'choosing the player count already set changes nothing')
    choose(lua, 'players', 2)
    check(life(lua) == (25,) * 4 and hist(lua, 3) == ('', 25), 'switching back to 2 players resets too')

    # history
    choose(lua, 'players', 2); choose(lua, 'start', 20)
    G.dialog_answer = True; G.tap(*strip(lua, 'reset'))
    check(hist(lua, 1) == ('', 20), 'Reset clears the history; the list starts at the starting life')
    for t in (1000, 1500, 2400):
        G.tap(*point(lua, 1, 'plus1'), t)
    check(hist(lua, 1) == ('3:23', 20), 'three quick +1 taps make one +3 entry')
    G.tap(*point(lua, 1, 'plus1'), 3500)
    check(hist(lua, 1)[0] == '3:23,1:24', 'a tap more than 1 s after the last one starts a new entry')
    G.tap(*point(lua, 1, 'minus5'), 3900); G.tap(*point(lua, 1, 'minus1'), 4500)
    check(hist(lua, 1)[0] == '3:23,-5:18', 'mixed taps net out (+1 -5 -1 = -5)')
    G.tap(*point(lua, 1, 'plus5'), 5000)
    check(hist(lua, 1)[0] == '3:23', 'an entry that nets to zero disappears')
    G.tap(*point(lua, 1, 'minus1'), 9000); G.tap(*point(lua, 2, 'minus1'), 9100); G.tap(*point(lua, 1, 'minus1'), 9200)
    check(hist(lua, 1)[0] == '3:23,-1:22,-1:21' and hist(lua, 2)[0] == '-1:19',
          "a tap on another player's total closes the entry")
    G.tap(*point(lua, 1, 'minus1'), 9300); G.tap(*point(lua, 1, 'num'), 9400); G.tap(*point(lua, 1, 'minus1'), 9500)
    check(hist(lua, 1)[0] == '3:23,-1:22,-2:20,-1:19', 'any other tap closes the entry too')
    G.key('up', 'down', 20000); G.key('up', 'up', 20050); G.key('up', 'down', 20300); G.key('up', 'down', 20600)
    check(hist(lua, 1)[0].endswith(',3:22'), 'side key presses combine like taps')
    G.tap(*point(lua, 1, 'plus1'))                      # no time on the event and no clock: its own entry
    G.tap(*point(lua, 1, 'plus1'))
    check(hist(lua, 1)[0].endswith(',3:22,1:23,1:24'), 'without a clock, every tap is its own entry')
    lua4 = fresh(G.storage['life.txt'])
    check(hist(lua4, 1) == hist(lua, 1) and hist(lua4, 2) == hist(lua, 2), 'history is restored on load')
    G.tap(*strip(lua, 'history')); G.key('back', 'down', 30000); G.key('back', 'up', 30100)
    check(page(lua) == 'counter', 'back closes the history page')
    G.tap(*strip(lua, 'reset'))
    for k in range(35):
        G.tap(*point(lua, 1, 'minus1'), 100000 + k * 5000)
    h, b = hist(lua, 1)
    check(len(h.split(',')) == 30 and b == 15 and h.endswith('-1:-15'), 'history keeps the latest 30 entries; the base moves up')
    G.tap(*strip(lua, 'reset')); G.tap(*point(lua, 2, 'plus1'), 1); G.tap(*point(lua, 2, 'minus1'), 2)
    choose(lua, 'start', 40)
    check(life(lua)[:2] == (40, 40) and hist(lua, 2) == ('', 40), 'a starting life applied at once clears the history')
    choose(lua, 'start', 30)

    # storm and mana counters
    def counters():
        return tuple(lua.eval('{__TEST.api.counters()}').values())

    def ctap(path):
        C = lua.eval('__TEST.api.counters_layout()')
        r = C
        for k in path:
            r = r[k]
        G.tap(*centre(r))

    for scr in ('portrait', 'landscape'):
        choose(lua, 'screen', scr)
        G.tap(*strip(lua, 'reset'))
        G.tap(*strip(lua, 'counters')); check(page(lua) == 'counters', '%s: Counters opens the counters page' % scr)
        w, h = screen(lua)
        C = lua.eval('__TEST.api.counters_layout()')
        boxes = [C.done, C.clear, C.newturn, C.storm.minus, C.storm.num, C.storm.plus]
        boxes += [C.rows[i][k] for i in range(1, 7) for k in ('minus', 'num', 'plus', 'label')]
        check(all(b.x >= 0 and b.y >= 0 and b.x + b.w <= w and b.y + b.h <= h for b in boxes), '%s: every counter fits on screen' % scr)
        flat = [(b.x, b.y, b.w, b.h) for b in boxes]
        check(all(a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]
                  for i, a in enumerate(flat) for b in flat[i + 1:]), '%s: no counter buttons overlap' % scr)
        before = life(lua)
        for _ in range(3): ctap(['storm', 'plus'])
        ctap(['storm', 'minus'])
        check(counters()[0] == 2, '%s: storm + and -' % scr)
        for i in range(1, 7):
            for _ in range(i): ctap(['rows', i, 'plus'])
        ctap(['rows', 1, 'minus']); ctap(['rows', 1, 'minus'])
        check(counters() == (2, 0, 2, 3, 4, 5, 6), '%s: each mana colour counts on its own, never below 0' % scr)
        check(life(lua) == before, '%s: the counters page leaves the life totals alone' % scr)
        cmds = draw(lua)
        check(not any(c[0] == 'text' and 'ERR' in str(c[3]) for c in cmds), '%s: counters page draws without errors' % scr)
        rects = [c for c in cmds if c[0] == 'rect']
        check(all(c[1] >= 0 and c[2] >= 0 and c[1] + c[3] <= w and c[2] + c[4] <= h for c in rects),
              '%s: counters page drawn on screen' % scr)
        check(len(cmds) < 600, '%s: counters page within the draw limit (%d)' % (scr, len(cmds)))
        if outdir:
            for k in range(5): ctap(['storm', 'plus'])
            render(draw(lua), screen(lua), os.path.join(outdir, 'counters-%s.png' % scr))
            for k in range(5): ctap(['storm', 'minus'])
        G.key('up', 'down', 40000 + len(scr)); check(life(lua) == before, '%s: side keys do nothing on the counters page' % scr)
        ctap(['clear'])
        check(counters() == (2, 0, 0, 0, 0, 0, 0), '%s: Clear mana empties the mana, storm stays' % scr)
        ctap(['rows', 4, 'plus']); ctap(['newturn'])
        check(counters() == (0,) * 7, '%s: New turn zeros storm and mana' % scr)
        ctap(['rows', 5, 'plus']); ctap(['storm', 'plus'])
        lua5 = fresh(G.storage['life.txt'])
        check(tuple(lua5.eval('{__TEST.api.counters()}').values()) == (1, 0, 0, 0, 0, 1, 0), '%s: counters are restored on load' % scr)
        ctap(['done']); check(page(lua) == 'counter', '%s: Done returns to the counter' % scr)
        G.tap(*strip(lua, 'counters')); G.key('back', 'down', 50000); G.key('back', 'up', 50100)
        check(page(lua) == 'counter', '%s: back closes the counters page' % scr)
        G.tap(*strip(lua, 'reset'))
        check(counters() == (0,) * 7, '%s: Reset zeros the counters too' % scr)
    G.tap(*strip(lua, 'counters')); ctap(['storm', 'plus']); ctap(['rows', 2, 'plus']); ctap(['done'])
    choose(lua, 'players', 4)
    check(counters() == (0,) * 7, 'changing the number of players zeros the counters')
    choose(lua, 'players', 2); choose(lua, 'screen', 'portrait')

    # no dialog on the host: tap twice
    choose(lua, 'screen', 'portrait')
    G.ctx.dialog = None; setlife(lua, 5, 7, 9, 11)
    G.tap(*strip(lua, 'reset')); check(life(lua) == (5, 7, 9, 11), 'without a dialog, the first reset tap only arms')
    G.tap(*strip(lua, 'reset')); check(life(lua) == (30,) * 4, 'without a dialog, the second reset tap resets')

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
        elif c[0] == 'circle':
            _, x, y, r = c
            d.ellipse([x - r, y - r, x + r, y + r], outline=0, width=1)
        elif c[0] == 'text':
            d.text((c[1], c[2]), str(c[3]), fill=0, font=f)
    im.save(out)


if __name__ == '__main__':
    main()
