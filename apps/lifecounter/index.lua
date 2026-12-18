-- Life Counter: a 2- or 4-player Magic: The Gathering life counter for the Xteink X4 Pro.
--
-- Every player has an area of the screen and a side it faces ('bottom', 'top', 'left' or
-- 'right'). Inside an area everything is laid out upright, as the player sitting at that side
-- sees it, and turned onto the screen when drawn; taps are turned back the same way before they
-- are tested. Life totals and button labels are drawn from filled rectangles (a 5x7 pixel font
-- whose digits look different upside down) because the host cannot rotate font text. Landscape uses the host's own screen rotation
-- (ctx.screen:set_orientation), which turns everything including taps.

local W, H = 480, 800
local SAVE_FILE = 'life.txt'
local MAX_PLAYERS = 4

local opts = { players = 2, start = 20, face = 'them', screen = 'portrait' }
local life = {}
for p = 1, MAX_PLAYERS do life[p] = opts.start end
local page = 'counter'          -- 'counter', 'history' or 'options'

-- history: per player the changes {d, total}, oldest first, and the total before the first
-- one (`base`). Taps on one player that come within MERGE_MS of each other make one entry, until
-- another player's total is changed or something else is tapped.
local HIST_MAX = 30
local MERGE_MS = 1000
local hist, base = {}, {}
for p = 1, MAX_PLAYERS do hist[p], base[p] = {}, opts.start end
local open = nil                -- the entry still taking taps: { p = player, t = time of last tap }

-- the Counters page: one shared storm count and one shared mana pool, per colour
local MANA = { { 'w', 'W' }, { 'u', 'U' }, { 'b', 'B' }, { 'r', 'R' }, { 'g', 'G' }, { 'c', 'C' } }
local storm = 0
local mana = {}
for _k, m in ipairs(MANA) do mana[m[1]] = 0 end
local ERR = nil
local reset_armed = false       -- fallback "tap again to confirm" when there is no dialog

------------------------------------------------------------------ screen

local function sync_screen()
  local okw, w = pcall(function() return tonumber(ctx.screen.width) end)
  local okh, h = pcall(function() return tonumber(ctx.screen.height) end)
  if okw and okh and w and h and w > 0 and h > 0 then W, H = w, h end
end

local function can_rotate()
  local ok, f = pcall(function() return ctx.screen and ctx.screen.set_orientation end)
  return ok and type(f) == 'function'
end

local function apply_orientation()
  if can_rotate() then pcall(function() ctx.screen:set_orientation(opts.screen) end) end
  sync_screen()
end

------------------------------------------------------------------ turning areas

-- the upright size of an area: a player at the left or right side sees it turned
local function local_size(a)
  if a.facing == 'left' or a.facing == 'right' then return a.h, a.w end
  return a.w, a.h
end

-- a rectangle in the area's upright coordinates -> screen coordinates
local function to_screen(a, x, y, w, h)
  local f = a.facing
  if f == 'top' then return a.x + a.w - x - w, a.y + a.h - y - h, w, h
  elseif f == 'left' then return a.x + a.w - y - h, a.y + x, h, w
  elseif f == 'right' then return a.x + y, a.y + a.h - x - w, h, w
  end
  return a.x + x, a.y + y, w, h
end

-- a screen point -> the area's upright coordinates
local function to_local(a, sx, sy)
  local f = a.facing
  if f == 'top' then return a.w - (sx - a.x), a.h - (sy - a.y)
  elseif f == 'left' then return sy - a.y, a.x + a.w - sx
  elseif f == 'right' then return a.y + a.h - sy, sx - a.x
  end
  return sx - a.x, sy - a.y
end

------------------------------------------------------------------ layout

local M = 10   -- margin

-- the buttons and number box of one player, in the area's upright coordinates (lw x lh)
local function player_layout(lw, lh)
  local r = {}
  if lw >= lh then
    -- wide: -5 over -1 on the left, +5 over +1 on the right, the number between
    local cw, bh = math.min(110, lw // 4 - 10), (lh - 3 * M) // 2
    r.minus5 = { x = M, y = M, w = cw, h = bh }
    r.minus1 = { x = M, y = 2 * M + bh, w = cw, h = bh }
    r.plus5 = { x = lw - M - cw, y = M, w = cw, h = bh }
    r.plus1 = { x = lw - M - cw, y = 2 * M + bh, w = cw, h = bh }
    r.num = { x = M + cw + 10, y = M, w = lw - 2 * (M + cw + 10), h = lh - 2 * M }
  elseif lw >= 300 then
    -- tall: the number on top, a row of -5 -1 +1 +5 below it
    local bh = 140
    local bw = (lw - 5 * M) // 4
    local by = lh - M - bh
    r.minus5 = { x = M, y = by, w = bw, h = bh }
    r.minus1 = { x = 2 * M + bw, y = by, w = bw, h = bh }
    r.plus1 = { x = 3 * M + 2 * bw, y = by, w = bw, h = bh }
    r.plus5 = { x = 4 * M + 3 * bw, y = by, w = bw, h = bh }
    r.num = { x = M, y = M, w = lw - 2 * M, h = lh - 3 * M - bh }
  else
    -- narrow and tall: the number on top, -5 over -1 on the left and +5 over +1 on the right
    local bh = 72
    local bw = (lw - 3 * M) // 2
    local y1 = lh - M - bh
    local y5 = y1 - M - bh
    r.minus5 = { x = M, y = y5, w = bw, h = bh }
    r.minus1 = { x = M, y = y1, w = bw, h = bh }
    r.plus5 = { x = 2 * M + bw, y = y5, w = bw, h = bh }
    r.plus1 = { x = 2 * M + bw, y = y1, w = bw, h = bh }
    r.num = { x = M, y = M, w = lw - 2 * M, h = y5 - 2 * M }
  end
  return r
end

local function area(x, y, w, h, facing)
  local a = { x = x, y = y, w = w, h = h, facing = facing }
  a.r = player_layout(local_size(a))
  return a
end

-- the whole counter page for the current screen size and options:
-- L.areas[p] for each player, the Reset and Options buttons, and the divider lines
local function layout()
  local L = { areas = {}, lines = {} }
  local same = (opts.face == 'me')
  local four = (opts.players == 4)
  if W > H then
    -- landscape: players left and right of a centre column; in 4-player each side is split
    -- into a top and a bottom player, who sit at the top and bottom long edges
    local sw = 120
    local hw = (W - sw) // 2
    local bh, gap = 56, 12
    local y0 = (H - 4 * bh - 3 * gap) // 2
    L.strip = { x = hw, y = 0, w = sw, h = H }
    L.reset = { x = hw + 5, y = y0, w = sw - 10, h = bh }
    L.history = { x = hw + 5, y = y0 + bh + gap, w = sw - 10, h = bh }
    L.counters = { x = hw + 5, y = y0 + 2 * (bh + gap), w = sw - 10, h = bh }
    L.options = { x = hw + 5, y = y0 + 3 * (bh + gap), w = sw - 10, h = bh }
    L.lines = { { hw, 0, hw, H }, { hw + sw, 0, hw + sw, H } }
    if four then
      local h2 = H // 2
      L.areas[1] = area(0, h2, hw, H - h2, 'bottom')
      L.areas[2] = area(W - hw, h2, hw, H - h2, 'bottom')
      L.areas[3] = area(W - hw, 0, hw, h2, same and 'bottom' or 'top')
      L.areas[4] = area(0, 0, hw, h2, same and 'bottom' or 'top')
      L.lines[3] = { 0, h2, hw, h2 }
      L.lines[4] = { W - hw, h2, W, h2 }
    else
      L.areas[1] = area(W - hw, 0, hw, H, 'bottom')
      L.areas[2] = area(0, 0, hw, H, same and 'bottom' or 'top')
    end
  else
    -- portrait: players above and below a centre strip; in 4-player each half is split into
    -- a left and a right player, who sit at the left and right long edges
    local sh = 56
    local hh = (H - sh) // 2
    local bw, bh = 104, 40
    local gap = (W - 4 * bw) // 5
    local by = hh + (sh - bh) // 2
    L.strip = { x = 0, y = hh, w = W, h = sh }
    L.reset = { x = gap, y = by, w = bw, h = bh }
    L.history = { x = 2 * gap + bw, y = by, w = bw, h = bh }
    L.counters = { x = 3 * gap + 2 * bw, y = by, w = bw, h = bh }
    L.options = { x = 4 * gap + 3 * bw, y = by, w = bw, h = bh }
    L.lines = { { 0, hh + 3, W, hh + 3 }, { 0, hh + sh - 3, W, hh + sh - 3 } }
    if four then
      local w2 = W // 2
      L.areas[1] = area(0, H - hh, w2, hh, same and 'bottom' or 'left')
      L.areas[2] = area(w2, H - hh, W - w2, hh, same and 'bottom' or 'right')
      L.areas[3] = area(w2, 0, W - w2, hh, same and 'bottom' or 'right')
      L.areas[4] = area(0, 0, w2, hh, same and 'bottom' or 'left')
      L.lines[3] = { w2, 0, w2, hh }
      L.lines[4] = { w2, H - hh, w2, H }
    else
      L.areas[1] = area(0, H - hh, W, hh, 'bottom')
      L.areas[2] = area(0, 0, W, hh, same and 'bottom' or 'top')
    end
  end
  return L
end

local OPTION_ROWS = {
  { key = 'players', label = 'Players', choices = { { 2, '2 players' }, { 4, '4 players' } } },
  { key = 'start', label = 'Starting life', choices = { { 20, '20' }, { 25, '25' }, { 30, '30' }, { 40, '40' } } },
  { key = 'face', label = 'Totals face', choices = { { 'them', 'Each player' }, { 'me', 'Same way' } } },
  { key = 'screen', label = 'Screen', choices = { { 'portrait', 'Portrait' }, { 'landscape', 'Landscape' } } },
}

-- the options page: per row a label position and one rect per choice; and the Done button
-- (top right, so the rows can use the rest of a landscape screen)
local function options_layout()
  local m = 20
  local step = math.min(150, (H - 76) // #OPTION_ROWS)
  local bh = math.min(70, step - 40)
  local rows, y = {}, 76
  for i, row in ipairs(OPTION_ROWS) do
    local n = #row.choices
    local bw = (W - (n + 1) * m) // n
    local r = { label_y = y, rects = {} }
    for k = 1, n do
      r.rects[k] = { x = m + (k - 1) * (bw + m), y = y + 32, w = bw, h = bh }
    end
    rows[i] = r
    y = y + step
  end
  return rows, { x = W - 170, y = 10, w = 150, h = 56 }
end

-- the Counters page, upright: the storm row, a row per mana colour, Clear mana, New turn, Done.
-- Each counter row is { minus, num, plus } plus where its label goes.
local function counters_layout()
  local C = { done = { x = W - 170, y = 10, w = 150, h = 56 }, rows = {} }
  local function row(x, y, w, h)
    -- a label column, then - / count / + across the rest
    local lab = 80
    local bw = math.min(110, (w - lab - 20) // 3)
    local r = { label = { x = x, y = y, w = lab, h = h } }
    r.minus = { x = x + lab, y = y, w = bw, h = h }
    r.plus = { x = x + w - bw, y = y, w = bw, h = h }
    r.num = { x = r.minus.x + bw + 10, y = y, w = r.plus.x - 10 - (r.minus.x + bw + 10), h = h }
    return r
  end
  if W > H then
    -- landscape: storm and the two buttons on the left, the mana rows on the right
    local cw = W // 2 - 30
    C.storm = row(20, 90, cw, 120)
    C.mana_label = { x = W // 2 + 10, y = 76 }
    for i = 1, #MANA do C.rows[i] = row(W // 2 + 10, 110 + (i - 1) * 60, cw, 52) end
    C.clear = { x = 20 + 80, y = 260, w = cw - 80, h = 64 }
    C.newturn = { x = 20 + 80, y = 344, w = cw - 80, h = 80 }
  else
    C.storm = row(20, 86, W - 40, 110)
    C.mana_label = { x = 20, y = 218 }
    C.clear = { x = W - 200, y = 210, w = 180, h = 44 }
    for i = 1, #MANA do C.rows[i] = row(20, 264 + (i - 1) * 72, W - 40, 62) end
    C.newturn = { x = 20, y = H - 92, w = W - 40, h = 76 }
  end
  return C
end

------------------------------------------------------------------ drawing helpers

-- a filled rectangle given in an area's upright coordinates
local function block(gg, a, x, y, w, h)
  local sx, sy, sw, sh = to_screen(a, x, y, w, h)
  gg:rect(sx, sy, sw, sh, { fill = true })
end

-- an outlined rectangle; `a` turns it from an area's upright coordinates (nil: screen)
local function frame(gg, r, a, lw)
  local x, y, w, h = r.x, r.y, r.w, r.h
  if a then x, y, w, h = to_screen(a, x, y, w, h) end
  gg:rect(x, y, w, h, { line_width = lw or 3 })
end

-- a 5x7 pixel font: its digits look different upside down, so a glance shows which way a
-- total faces ('0' is slashed so it differs from 'O'-like shapes)
local PIXEL = {
  ['0'] = { '.###.', '#...#', '#..##', '#.#.#', '##..#', '#...#', '.###.' },
  ['1'] = { '..#..', '.##..', '..#..', '..#..', '..#..', '..#..', '.###.' },
  ['2'] = { '.###.', '#...#', '....#', '...#.', '..#..', '.#...', '#####' },
  ['3'] = { '#####', '...#.', '..#..', '...#.', '....#', '#...#', '.###.' },
  ['4'] = { '...#.', '..##.', '.#.#.', '#..#.', '#####', '...#.', '...#.' },
  ['5'] = { '#####', '#....', '####.', '....#', '....#', '#...#', '.###.' },
  ['6'] = { '..##.', '.#...', '#....', '####.', '#...#', '#...#', '.###.' },
  ['7'] = { '#####', '....#', '...#.', '..#..', '.#...', '.#...', '.#...' },
  ['8'] = { '.###.', '#...#', '#...#', '.###.', '#...#', '#...#', '.###.' },
  ['9'] = { '.###.', '#...#', '#...#', '.####', '....#', '...#.', '.##..' },
  ['-'] = { '.....', '.....', '.....', '#####', '.....', '.....', '.....' },
  ['+'] = { '.....', '..#..', '..#..', '#####', '..#..', '..#..', '.....' },
}

-- each glyph as a few rectangles {column, row, width, height} that cover its pixels: a run of
-- pixels in a row, grown down while the rows below have the same run. Fewer draw commands.
local RECTS = {}
for ch, rows in pairs(PIXEL) do
  local on = function(r, c) return rows[r] and rows[r]:sub(c, c) == '#' end
  local covered, rects = {}, {}
  for r = 1, 7 do
    for c = 1, 5 do
      if on(r, c) and not covered[r * 8 + c] then
        local c2 = c
        while c2 < 5 and on(r, c2 + 1) do c2 = c2 + 1 end
        local r2, grow = r, true
        while grow and r2 < 7 do
          for cc = c, c2 do
            if not on(r2 + 1, cc) then grow = false end
          end
          if grow then r2 = r2 + 1 end
        end
        for rr = r, r2 do
          for cc = c, c2 do covered[rr * 8 + cc] = true end
        end
        rects[#rects + 1] = { c - 1, r - 1, c2 - c + 1, r2 - r + 1 }
      end
    end
  end
  RECTS[ch] = rects
end

local function string_width(s, px) return (#s * 6 - 1) * px end

-- a string in the pixel font, `px` pixels per font pixel, with its top left at (x, y)
-- (characters are 5 wide with a 1-pixel gap, 7 tall); returns the number of rectangles drawn
local function draw_text_at(gg, a, s, x, y, px)
  local n = 0
  for i = 1, #s do
    local cx = x + (i - 1) * 6 * px
    for _k, q in ipairs(RECTS[s:sub(i, i)] or {}) do
      block(gg, a, cx + q[1] * px, y + q[2] * px, q[3] * px, q[4] * px)
      n = n + 1
    end
  end
  return n
end

-- a string in the pixel font, centred in the box
local function draw_string(gg, a, s, box, px)
  return draw_text_at(gg, a, s, box.x + (box.w - string_width(s, px)) // 2, box.y + (box.h - 7 * px) // 2, px)
end

local MAX_PX = 26

-- the largest pixel size (up to MAX_PX) at which `n` characters fit in the box
local function pixel_size(n, box)
  return math.max(1, math.min(MAX_PX, (box.h - 20) // 7, (box.w - 10) // (n * 6 - 1)))
end

-- a plus or minus sign centred in a button
local function draw_sign(gg, a, r, plus)
  local len, t = math.min(44, r.w - 30, r.h - 30), 10
  local cx, cy = r.x + r.w // 2, r.y + r.h // 2
  block(gg, a, cx - len // 2, cy - t // 2, len, t)
  if plus then block(gg, a, cx - t // 2, cy - len // 2, t, len) end
end

local LABEL5_PX = 9

local function draw_player(gg, a, p)
  local r = a.r
  for _k, name in ipairs({ 'minus5', 'minus1', 'plus1', 'plus5' }) do frame(gg, r[name], a) end
  draw_sign(gg, a, r.minus1, false)
  draw_sign(gg, a, r.plus1, true)
  -- the +5 / -5 labels: LABEL5_PX per pixel, smaller when the button is small
  local lpx = math.max(1, math.min(LABEL5_PX, (r.plus5.w - 16) // 11, (r.plus5.h - 16) // 7))
  draw_string(gg, a, '-5', r.minus5, lpx)
  draw_string(gg, a, '+5', r.plus5, lpx)
  local s = tostring(life[p])
  draw_string(gg, a, s, r.num, pixel_size(#s, r.num))
end

-- one player's history in their area, facing them, in tiny text, oldest at the top: the total
-- the list starts from, a rule, then "change | total" lines down to the newest. When the list is
-- longer than the area, or than the area's share of the ~1000 draw commands a screen allows, the
-- oldest lines are left off so the newest stay in view.
local HIST_PX = 2
local DRAW_BUDGET = 720

local function text_cost(s)
  local n = 0
  for i = 1, #s do n = n + #(RECTS[s:sub(i, i)] or {}) end
  return n
end

local function draw_history(gg, a, p, budget)
  local lw, lh = local_size(a)
  local px = HIST_PX
  local line = 9 * px + 4
  local colw = string_width('-000', px)
  local mid = 24                                   -- the space for the divider between the columns
  local x0 = (lw - (2 * colw + mid)) // 2
  local xdiv = x0 + colw + mid // 2 - 1
  local h = hist[p]
  local top = M + 6
  local rows = (lh - M - top + 4) // line          -- lines that fit in the area
  -- the newest entries that fit the space and the budget, counting back from the end
  local first, used = #h + 1, 0
  while first > 1 and #h - first + 1 < rows do
    local cost = text_cost(string.format('%+d', h[first - 1][1])) + text_cost(tostring(h[first - 1][2]))
    if used + cost > budget then break end
    used = used + cost
    first = first - 1
  end
  local y = top
  -- the starting total and the rule, when every entry is shown and there is a line to spare
  if first == 1 and #h < rows then
    draw_text_at(gg, a, tostring(base[p]), x0 + colw + mid, y, px)
    y = y + line
    block(gg, a, x0, y - 4, 2 * colw + mid, 2)
    y = y + 2
  end
  local y_list = y
  for i = first, #h do
    local ch, tot = string.format('%+d', h[i][1]), tostring(h[i][2])
    draw_text_at(gg, a, ch, x0 + colw - string_width(ch, px), y, px)
    draw_text_at(gg, a, tot, x0 + colw + mid, y, px)
    y = y + line
  end
  if first <= #h then block(gg, a, xdiv, y_list, 2, y - y_list - 4) end   -- the divider
end

local function font(name)
  local ok, f = pcall(function() return ctx.fonts[name] end)
  return ok and f or nil
end

local function text_centred(gg, s, r, fname)
  local f = font(fname)
  local tw, lh = #s * 14, 30
  pcall(function() tw = f:measure(s) end)
  pcall(function() lh = f.line_height end)
  if tw > r.w - 8 and fname ~= 'small' then return text_centred(gg, s, r, 'small') end
  gg:text(r.x + (r.w - tw) // 2, r.y + (r.h - lh) // 2, s, { font = f })
end

------------------------------------------------------------------ state

local function save()
  pcall(function()
    local t = {}
    for p = 1, MAX_PLAYERS do t[#t + 1] = 'p' .. p .. '=' .. life[p] end
    for p = 1, MAX_PLAYERS do
      local e = {}
      for i, h in ipairs(hist[p]) do e[i] = h[1] .. ':' .. h[2] end
      t[#t + 1] = 'b' .. p .. '=' .. base[p]
      t[#t + 1] = 'h' .. p .. '=' .. table.concat(e, ',')
    end
    for _k, row in ipairs(OPTION_ROWS) do t[#t + 1] = row.key .. '=' .. tostring(opts[row.key]) end
    local m = {}
    for i, c in ipairs(MANA) do m[i] = mana[c[1]] end
    t[#t + 1] = 'storm=' .. storm
    t[#t + 1] = 'mana=' .. table.concat(m, ',')
    ctx.storage:write(SAVE_FILE, table.concat(t, '\n') .. '\n')
  end)
end

local function load()
  local ok, s = pcall(function() return ctx.storage:read(SAVE_FILE) end)
  if not ok or type(s) ~= 'string' then return end
  for p = 1, MAX_PLAYERS do
    local v = s:match('p' .. p .. '=(%-?%d+)')
    if v then life[p] = tonumber(v) end
  end
  for _k, row in ipairs(OPTION_ROWS) do
    local v = s:match(row.key .. '=(%w+)')
    for _j, choice in ipairs(row.choices) do
      if v and tostring(choice[1]) == v then opts[row.key] = choice[1] end
    end
  end
  for p = 1, MAX_PLAYERS do
    local b = s:match('\nb' .. p .. '=(%-?%d+)') or s:match('^b' .. p .. '=(%-?%d+)')
    base[p] = tonumber(b) or opts.start
    hist[p] = {}
    local line = s:match('\nh' .. p .. '=([^\n]*)') or ''
    for d, tot in line:gmatch('(%-?%d+):(%-?%d+)') do
      hist[p][#hist[p] + 1] = { tonumber(d), tonumber(tot) }
    end
  end
  storm = tonumber(s:match('\nstorm=(%d+)')) or 0
  local i = 0
  for v in (s:match('\nmana=([%d,]*)') or ''):gmatch('%d+') do
    i = i + 1
    if MANA[i] then mana[MANA[i][1]] = tonumber(v) end
  end
end

local function now_ms(t)
  if t then return t end
  local ok, v = pcall(function() return ctx.clock:millis() end)
  return ok and tonumber(v) or nil
end

-- change a total and record it: added to the open entry while the same player's taps keep
-- coming within MERGE_MS, otherwise a new entry; an entry that nets to zero is dropped
local function change(p, d, t)
  t = now_ms(t)
  life[p] = life[p] + d
  reset_armed = false
  local h = hist[p]
  if open and open.p == p and t and open.t and t - open.t >= 0 and t - open.t <= MERGE_MS and #h > 0 then
    h[#h][1] = h[#h][1] + d
    h[#h][2] = life[p]
    if h[#h][1] == 0 then table.remove(h) end
  else
    h[#h + 1] = { d, life[p] }
    while #h > HIST_MAX do
      base[p] = h[1][2]
      table.remove(h, 1)
    end
  end
  open = { p = p, t = t }
  save()
end

local function clear_counters()
  storm = 0
  for _k, m in ipairs(MANA) do mana[m[1]] = 0 end
end

local function clear_history()
  for p = 1, MAX_PLAYERS do hist[p], base[p] = {}, life[p] end
  open = nil
end

local function do_reset()
  for p = 1, MAX_PLAYERS do life[p] = opts.start end
  clear_history()
  clear_counters()
  reset_armed = false
  save()
end

local function ask_reset()
  local ok = pcall(function()
    ctx.dialog:confirm({ title = 'Reset', text = 'Set every life total back to ' .. opts.start .. '?' },
      function(_c, yes)
        if yes then do_reset() end
        pcall(function() ctx:invalidate() end)
      end)
  end)
  if not ok then
    -- no dialog on this host: the first tap arms, the second resets
    if reset_armed then do_reset() else reset_armed = true end
  end
end

local function set_option(key, value)
  if opts[key] == value then return end
  local old = opts[key]
  opts[key] = value
  if key == 'start' then
    -- a new starting life applies at the next Reset, or at once while nobody's total has changed
    local untouched = true
    for p = 1, MAX_PLAYERS do
      if life[p] ~= old then untouched = false end
    end
    if untouched then
      for p = 1, MAX_PLAYERS do life[p] = value end
      clear_history()
    end
  end
  if key == 'players' then
    -- a different number of players is a new game: totals back to the starting life
    for p = 1, MAX_PLAYERS do life[p] = opts.start end
    clear_history()
    clear_counters()
  end
  if key == 'screen' then apply_orientation() end
  save()
end

------------------------------------------------------------------ input

local function inside(r, x, y)
  return x >= r.x and x < r.x + r.w and y >= r.y and y < r.y + r.h
end

local STEPS = { minus5 = -5, minus1 = -1, plus1 = 1, plus5 = 5 }

-- a tap on the counter or history page; `t` is the event time
local function tap_counter(x, y, t)
  local L = layout()
  if inside(L.reset, x, y) then open = nil; ask_reset(); return end
  if inside(L.history, x, y) then
    open, reset_armed = nil, false
    page = (page == 'history') and 'counter' or 'history'
    return
  end
  if inside(L.counters, x, y) then open, reset_armed = nil, false; page = 'counters'; return end
  if inside(L.options, x, y) then open, reset_armed = nil, false; page = 'options'; return end
  reset_armed = false
  if page == 'counter' then
    for p, a in ipairs(L.areas) do
      if inside(a, x, y) then
        local lx, ly = to_local(a, x, y)
        for name, d in pairs(STEPS) do
          if inside(a.r[name], lx, ly) then change(p, d, t); return end
        end
      end
    end
  end
  open = nil                    -- any other tap closes the entry
end

local function tap_counters(x, y)
  local C = counters_layout()
  if inside(C.done, x, y) then page = 'counter'; return end
  if inside(C.newturn, x, y) then clear_counters(); save(); return end
  if inside(C.clear, x, y) then
    for _k, m in ipairs(MANA) do mana[m[1]] = 0 end
    save()
    return
  end
  if inside(C.storm.minus, x, y) then storm = math.max(0, storm - 1); save(); return end
  if inside(C.storm.plus, x, y) then storm = storm + 1; save(); return end
  for i, m in ipairs(MANA) do
    local r = C.rows[i]
    if inside(r.minus, x, y) then mana[m[1]] = math.max(0, mana[m[1]] - 1); save(); return end
    if inside(r.plus, x, y) then mana[m[1]] = mana[m[1]] + 1; save(); return end
  end
end

local function tap_options(x, y)
  local rows, done = options_layout()
  if inside(done, x, y) then page = 'counter'; return end
  for i, row in ipairs(OPTION_ROWS) do
    for k, choice in ipairs(row.choices) do
      if inside(rows[i].rects[k], x, y) then set_option(row.key, choice[1]); return end
    end
  end
end

-- side buttons send several events per press: keep the first "down", skip repeats within 250 ms
local KEY_GAP_MS = 250
local last_key, last_key_ms = nil, nil
local function key_accepted(ev)
  if ev.phase ~= nil and ev.phase ~= 'down' then return false end
  local t = tonumber(ev.time_ms)
  if t and last_key == ev.key and last_key_ms and t - last_key_ms >= 0 and t - last_key_ms < KEY_GAP_MS then
    return false
  end
  last_key, last_key_ms = ev.key, t
  return true
end

------------------------------------------------------------------ host hooks

-- the counter, or with `history` each player's history in place of their buttons and total
local function draw_counter(gg, history)
  local L = layout()
  for p, a in ipairs(L.areas) do
    if history then draw_history(gg, a, p, DRAW_BUDGET // #L.areas) else draw_player(gg, a, p) end
  end
  for _k, l in ipairs(L.lines) do gg:line(l[1], l[2], l[3], l[4]) end
  frame(gg, L.reset)
  text_centred(gg, reset_armed and 'Sure?' or 'Reset', L.reset, 'medium')
  frame(gg, L.history)
  if history then
    local r = L.history
    frame(gg, { x = r.x + 5, y = r.y + 5, w = r.w - 10, h = r.h - 10 }, nil, 2)
  end
  text_centred(gg, 'History', L.history, 'medium')
  frame(gg, L.counters)
  text_centred(gg, 'Counters', L.counters, 'medium')
  frame(gg, L.options)
  text_centred(gg, 'Options', L.options, 'medium')
end

local SCREEN = { x = 0, y = 0, w = 0, h = 0, facing = 'bottom' }   -- draws straight onto the screen

local function draw_count_row(gg, r, label, value, ring)
  if ring then
    -- a mana symbol: the colour's letter in a circle
    local cx, cy = r.label.x + r.label.w // 2 - 6, r.label.y + r.label.h // 2
    local rad = math.min(26, r.label.h // 2 - 2)
    for o = 0, 2 do pcall(function() gg:circle(cx, cy, rad - o) end) end
    text_centred(gg, label, { x = cx - rad, y = cy - rad, w = 2 * rad, h = 2 * rad }, 'large')
  else
    text_centred(gg, label, r.label, 'large')
  end
  frame(gg, r.minus)
  frame(gg, r.plus)
  draw_sign(gg, SCREEN, r.minus, false)
  draw_sign(gg, SCREEN, r.plus, true)
  local s = tostring(value)
  draw_string(gg, SCREEN, s, r.num, math.max(1, math.min(r.num.h // 9, (r.num.w - 10) // (#s * 6 - 1))))
end

local function draw_counters(gg)
  local C = counters_layout()
  gg:text(20, 20, 'Storm & mana', { font = font('large') })
  frame(gg, C.done)
  text_centred(gg, 'Done', C.done, 'large')
  draw_count_row(gg, C.storm, 'Storm', storm, false)
  gg:text(C.mana_label.x, C.mana_label.y, 'Mana', { font = font('large') })
  for i, m in ipairs(MANA) do draw_count_row(gg, C.rows[i], m[2], mana[m[1]], true) end
  frame(gg, C.clear)
  text_centred(gg, 'Clear mana', C.clear, 'medium')
  frame(gg, C.newturn)
  text_centred(gg, 'New turn', C.newturn, 'large')
end

local function draw_options(gg)
  gg:text(20, 20, 'Options', { font = font('large') })
  local rows, done = options_layout()
  for i, row in ipairs(OPTION_ROWS) do
    gg:text(20, rows[i].label_y, row.label, { font = font('medium') })
    for k, choice in ipairs(row.choices) do
      local r = rows[i].rects[k]
      local selected = (opts[row.key] == choice[1])
      frame(gg, r, nil, selected and 3 or 1)
      if selected then frame(gg, { x = r.x + 6, y = r.y + 6, w = r.w - 12, h = r.h - 12 }, nil, 2) end
      text_centred(gg, choice[2], r, 'large')
    end
  end
  frame(gg, done)
  text_centred(gg, 'Done', done, 'large')
end

function on_draw(c, gg)
  if not gg then return end
  local ok, e = pcall(function()
    sync_screen()
    gg:clear(0)
    if page == 'options' then draw_options(gg)
    elseif page == 'counters' then draw_counters(gg)
    else draw_counter(gg, page == 'history') end
    if ERR then gg:text(8, 8, 'ERR ' .. ERR:sub(1, 40), { font = font('small') }) end
  end)
  if not ok then pcall(function() gg:text(8, 8, 'draw ERR ' .. tostring(e):sub(1, 40)) end) end
end

function on_input(c, ev)
  ERR = nil
  local handled = true
  local ok, e = pcall(function()
    if type(ev) ~= 'table' then return end
    sync_screen()
    if ev.type == 'pointer' and ev.phase == 'up' then
      if page == 'options' then tap_options(ev.x or 0, ev.y or 0)
      elseif page == 'counters' then tap_counters(ev.x or 0, ev.y or 0)
      else tap_counter(ev.x or 0, ev.y or 0, tonumber(ev.time_ms)) end
    elseif ev.type == 'key' then
      if ev.key == 'back' then
        -- Back acts on its release: it closes Options, History or Counters; on the counter the host offers
        -- to leave
        if ev.phase ~= 'up' and ev.phase ~= nil then return end
        if page ~= 'counter' then page = 'counter' else handled = false end
        return
      end
      if page ~= 'counter' or not key_accepted(ev) then return end
      if ev.key == 'up' then change(1, 1, tonumber(ev.time_ms))
      elseif ev.key == 'down' then change(1, -1, tonumber(ev.time_ms)) end
    end
  end)
  if not ok then ERR = tostring(e) end
  pcall(function() ctx:invalidate() end)
  return handled
end

function on_load(c)
  load()
  if opts.screen == 'landscape' then apply_orientation() else sync_screen() end
end

function on_leave()
  save()
end

if rawget(_G, '__TEST') then
  __TEST.api = {
    life = function() return life[1], life[2], life[3], life[4] end,
    set = function(...)
      local v = { ... }
      for p = 1, MAX_PLAYERS do life[p] = v[p] or opts.start end
    end,
    opts = function() return opts end,
    page = function() return page end,
    counters = function() return storm, mana.w, mana.u, mana.b, mana.r, mana.g, mana.c end,
    counters_layout = counters_layout,
    hist = function(p)
      local t = {}
      for i, h in ipairs(hist[p]) do t[i] = h[1] .. ':' .. h[2] end
      return table.concat(t, ','), base[p]
    end,
    layout = layout,
    options_layout = options_layout,
    option_index = function(key)
      for i, row in ipairs(OPTION_ROWS) do
        if row.key == key then return i end
      end
    end,
    -- the screen point at the centre of player p's button `name`
    point = function(p, name)
      local a = layout().areas[p]
      local r = a.r[name]
      local x, y, w, h = to_screen(a, r.x, r.y, r.w, r.h)
      return x + w // 2, y + h // 2
    end,
  }
end
