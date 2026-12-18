-- Life Counter: a two-player Magic: The Gathering life counter for the Xteink X4 Pro.
--
-- Each player's half is described in upright coordinates. When the opponent's total faces them,
-- their half is "my" half turned 180 degrees around the screen's centre, so it reads correctly
-- from across the table. Life totals and button labels are drawn from filled rectangles
-- (seven-segment style) because the host cannot rotate font text. Landscape uses the host's own
-- screen rotation (ctx.screen:set_orientation), which turns everything including taps.

local W, H = 480, 800
local START = 20
local SAVE_FILE = 'life.txt'

local life = { START, START }   -- [1] = me, [2] = opponent
local opts = { face = 'them', screen = 'portrait' }
local page = 'counter'          -- 'counter' or 'options'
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

------------------------------------------------------------------ layout

local M = 10   -- margin

-- the buttons and number box of one player's half, upright for the player at its bottom edge
local function half_layout(hx, hy, hw, hh)
  local r = {}
  if hw >= hh then
    -- wide half (portrait screen): -5 over -1 on the left, +5 over +1 on the right
    local cw, bh = 110, (hh - 3 * M) // 2
    r.minus5 = { x = hx + M, y = hy + M, w = cw, h = bh }
    r.minus1 = { x = hx + M, y = hy + 2 * M + bh, w = cw, h = bh }
    r.plus5 = { x = hx + hw - M - cw, y = hy + M, w = cw, h = bh }
    r.plus1 = { x = hx + hw - M - cw, y = hy + 2 * M + bh, w = cw, h = bh }
    r.num = { x = hx + M + cw + 10, y = hy + M, w = hw - 2 * (M + cw + 10), h = hh - 2 * M }
  else
    -- tall half (landscape screen): the number on top, a row of -5 -1 +1 +5 below it
    local bh = 140
    local bw = (hw - 5 * M) // 4
    local by = hy + hh - M - bh
    r.minus5 = { x = hx + M, y = by, w = bw, h = bh }
    r.minus1 = { x = hx + 2 * M + bw, y = by, w = bw, h = bh }
    r.plus1 = { x = hx + 3 * M + 2 * bw, y = by, w = bw, h = bh }
    r.plus5 = { x = hx + 4 * M + 3 * bw, y = by, w = bw, h = bh }
    r.num = { x = hx + M, y = hy + M, w = hw - 2 * M, h = hh - 3 * M - bh }
  end
  return r
end

-- the whole counter page for the current screen size and options
local function layout()
  local L = { turned = (opts.face == 'them') }
  local opp
  if W > H then
    local sw = 120
    local hw = (W - sw) // 2
    L[1] = half_layout(W - hw, 0, hw, H)
    opp = { 0, 0, hw, H }
    L.strip = { x = hw, y = 0, w = sw, h = H }
    L.reset = { x = hw + 5, y = H // 2 - 90, w = sw - 10, h = 80 }
    L.options = { x = hw + 5, y = H // 2 + 10, w = sw - 10, h = 80 }
  else
    local sh = 80
    local hh = (H - sh) // 2
    L[1] = half_layout(0, H - hh, W, hh)
    opp = { 0, 0, W, hh }
    L.strip = { x = 0, y = hh, w = W, h = sh }
    L.reset = { x = 30, y = hh + M, w = 190, h = sh - 2 * M }
    L.options = { x = W - 220, y = hh + M, w = 190, h = sh - 2 * M }
  end
  L[2] = L.turned and L[1] or half_layout(opp[1], opp[2], opp[3], opp[4])
  return L
end

local OPTION_ROWS = {
  { key = 'face', label = "Opponent's total", choices = { { 'them', 'Faces them' }, { 'me', 'Faces me' } } },
  { key = 'screen', label = 'Screen', choices = { { 'portrait', 'Portrait' }, { 'landscape', 'Landscape' } } },
}

-- the options page: per row a label position and one rect per choice; and the Done button
local function options_layout()
  local m = 20
  local bw = (W - 3 * m) // 2
  local rows, y = {}, 80
  for i, row in ipairs(OPTION_ROWS) do
    local r = { label_y = y, rects = {} }
    for k = 1, #row.choices do
      r.rects[k] = { x = m + (k - 1) * (bw + m), y = y + 40, w = bw, h = 70 }
    end
    rows[i] = r
    y = y + 150
  end
  return rows, { x = (W - 200) // 2, y = H - 100, w = 200, h = 70 }
end

------------------------------------------------------------------ drawing helpers

-- a filled rectangle, turned 180 degrees about the screen's centre when `turned`
local function block(gg, x, y, w, h, turned)
  if turned then x, y = W - x - w, H - y - h end
  gg:rect(x, y, w, h, { fill = true })
end

-- an outlined rectangle, turned the same way
local function frame(gg, r, turned, lw)
  local x, y = r.x, r.y
  if turned then x, y = W - x - r.w, H - y - r.h end
  gg:rect(x, y, r.w, r.h, { line_width = lw or 3 })
end

-- seven-segment characters: a top, b upper right, c lower right, d bottom, e lower left,
-- f upper left, g middle; '+' is drawn as a cross
local SEGMENTS = {
  ['0'] = 'abcdef', ['1'] = 'bc', ['2'] = 'abged', ['3'] = 'abgcd', ['4'] = 'fgbc',
  ['5'] = 'afgcd', ['6'] = 'afgedc', ['7'] = 'abc', ['8'] = 'abcdefg', ['9'] = 'abcdfg',
  ['-'] = 'g',
}

local function segment_rect(s, x, y, w, h, t)
  local half = h // 2
  if s == 'a' then return x, y, w, t
  elseif s == 'b' then return x + w - t, y, t, half + t // 2
  elseif s == 'c' then return x + w - t, y + half - t // 2, t, h - half + t // 2
  elseif s == 'd' then return x, y + h - t, w, t
  elseif s == 'e' then return x, y + half - t // 2, t, h - half + t // 2
  elseif s == 'f' then return x, y, t, half + t // 2
  elseif s == 'g' then return x, y + half - t // 2, w, t
  end
end

local function draw_char(gg, ch, x, y, w, h, t, turned)
  if ch == '+' then
    block(gg, x, y + h // 2 - t // 2, w, t, turned)
    block(gg, x + (w - t) // 2, y + h // 2 - w // 2, t, w, turned)
    return
  end
  local segs = SEGMENTS[ch]
  if not segs then return end
  for s in segs:gmatch('.') do
    local sx, sy, sw, sh = segment_rect(s, x, y, w, h, t)
    block(gg, sx, sy, sw, sh, turned)
  end
end

-- character size: width = h/2, gap = h*0.15, stroke = h/9
local function char_metrics(h)
  return h // 2, h * 15 // 100, math.max(6, h // 9)
end

-- a string of drawn characters, `h` tall, centred in the box (box in upright coordinates)
local function draw_string(gg, s, box, h, turned)
  local w, gap, t = char_metrics(h)
  local total = #s * w + (#s - 1) * gap
  local x = box.x + (box.w - total) // 2
  local y = box.y + (box.h - h) // 2
  for i = 1, #s do
    draw_char(gg, s:sub(i, i), x + (i - 1) * (w + gap), y, w, h, t, turned)
  end
end

local MAX_DIGIT_H = 180

-- the largest digit height (up to MAX_DIGIT_H) at which `n` characters fit in the box
local function digit_height(n, box)
  return math.min(MAX_DIGIT_H, box.h - 20, (box.w - 10) * 20 // (n * 10 + (n - 1) * 3))
end

-- a plus or minus sign centred in a button
local SIGN_LEN, SIGN_T = 44, 10
local function draw_sign(gg, r, plus, turned)
  local cx, cy = r.x + r.w // 2, r.y + r.h // 2
  block(gg, cx - SIGN_LEN // 2, cy - SIGN_T // 2, SIGN_LEN, SIGN_T, turned)
  if plus then block(gg, cx - SIGN_T // 2, cy - SIGN_LEN // 2, SIGN_T, SIGN_LEN, turned) end
end

local LABEL5_H = 56

local function draw_half(gg, L, p)
  local turned = (p == 2 and L.turned)
  local r = L[p]
  for _k, name in ipairs({ 'minus5', 'minus1', 'plus1', 'plus5' }) do frame(gg, r[name], turned) end
  draw_sign(gg, r.minus1, false, turned)
  draw_sign(gg, r.plus1, true, turned)
  -- the +5 / -5 labels: as tall as LABEL5_H, smaller when the button is narrow
  local lh = math.min(LABEL5_H, (r.plus5.w - 20) * 20 // 23)
  draw_string(gg, '-5', r.minus5, lh, turned)
  draw_string(gg, '+5', r.plus5, lh, turned)
  local s = tostring(life[p])
  draw_string(gg, s, r.num, digit_height(#s, r.num), turned)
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
  gg:text(r.x + (r.w - tw) // 2, r.y + (r.h - lh) // 2, s, { font = f })
end

------------------------------------------------------------------ state

local function save()
  pcall(function()
    ctx.storage:write(SAVE_FILE, 'p1=' .. life[1] .. '\np2=' .. life[2] ..
      '\nface=' .. opts.face .. '\nscreen=' .. opts.screen .. '\n')
  end)
end

local function load()
  local ok, s = pcall(function() return ctx.storage:read(SAVE_FILE) end)
  if not ok or type(s) ~= 'string' then return end
  local p1, p2 = s:match('p1=(%-?%d+)'), s:match('p2=(%-?%d+)')
  if p1 then life[1] = tonumber(p1) end
  if p2 then life[2] = tonumber(p2) end
  local face, screen = s:match('face=(%a+)'), s:match('screen=(%a+)')
  if face == 'them' or face == 'me' then opts.face = face end
  if screen == 'portrait' or screen == 'landscape' then opts.screen = screen end
end

local function change(p, d)
  life[p] = life[p] + d
  reset_armed = false
  save()
end

local function do_reset()
  life[1], life[2] = START, START
  reset_armed = false
  save()
end

local function ask_reset()
  local ok = pcall(function()
    ctx.dialog:confirm({ title = 'Reset', text = 'Set both life totals back to ' .. START .. '?' },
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
  opts[key] = value
  if key == 'screen' then apply_orientation() end
  save()
end

------------------------------------------------------------------ input

local function inside(r, x, y)
  return x >= r.x and x < r.x + r.w and y >= r.y and y < r.y + r.h
end

local STEPS = { minus5 = -5, minus1 = -1, plus1 = 1, plus5 = 5 }

local function tap_counter(x, y)
  local L = layout()
  if inside(L.reset, x, y) then ask_reset(); return end
  if inside(L.options, x, y) then reset_armed = false; page = 'options'; return end
  reset_armed = false
  for p = 1, 2 do
    local tx, ty = x, y
    if p == 2 and L.turned then tx, ty = W - x, H - y end   -- turn the tap back
    for name, d in pairs(STEPS) do
      if inside(L[p][name], tx, ty) then change(p, d); return end
    end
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

local function draw_counter(gg)
  local L = layout()
  draw_half(gg, L, 2)
  draw_half(gg, L, 1)
  local s = L.strip
  if W > H then
    gg:line(s.x, 0, s.x, H); gg:line(s.x + s.w, 0, s.x + s.w, H)
  else
    gg:line(0, s.y + 5, W, s.y + 5); gg:line(0, s.y + s.h - 5, W, s.y + s.h - 5)
  end
  local fname = W > H and 'medium' or 'large'
  frame(gg, L.reset, false)
  text_centred(gg, reset_armed and 'Sure?' or 'Reset', L.reset, fname)
  frame(gg, L.options, false)
  text_centred(gg, 'Options', L.options, fname)
end

local function draw_options(gg)
  gg:text(20, 20, 'Options', { font = font('large') })
  local rows, done = options_layout()
  for i, row in ipairs(OPTION_ROWS) do
    gg:text(20, rows[i].label_y, row.label, { font = font('medium') })
    for k, choice in ipairs(row.choices) do
      local r = rows[i].rects[k]
      local selected = (opts[row.key] == choice[1])
      frame(gg, r, false, selected and 3 or 1)
      if selected then frame(gg, { x = r.x + 6, y = r.y + 6, w = r.w - 12, h = r.h - 12 }, false, 2) end
      text_centred(gg, choice[2], r, 'large')
    end
  end
  frame(gg, done, false)
  text_centred(gg, 'Done', done, 'large')
end

function on_draw(c, gg)
  if not gg then return end
  local ok, e = pcall(function()
    sync_screen()
    gg:clear(0)
    if page == 'options' then draw_options(gg) else draw_counter(gg) end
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
      else tap_counter(ev.x or 0, ev.y or 0) end
    elseif ev.type == 'key' then
      if ev.key == 'back' then
        -- Back acts on its release: it closes Options; on the counter the host offers to leave
        if ev.phase ~= 'up' and ev.phase ~= nil then return end
        if page == 'options' then page = 'counter' else handled = false end
        return
      end
      if page ~= 'counter' or not key_accepted(ev) then return end
      if ev.key == 'up' then change(1, 1)
      elseif ev.key == 'down' then change(1, -1) end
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
    life = function() return life[1], life[2] end,
    set = function(a, b) life[1], life[2] = a, b end,
    opts = function() return opts.face, opts.screen end,
    page = function() return page end,
    layout = layout,
    options_layout = options_layout,
    digit_height = digit_height,
  }
end
