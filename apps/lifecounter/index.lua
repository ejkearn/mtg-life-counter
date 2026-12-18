-- Life Counter: a two-player Magic: The Gathering life counter for the Xteink X4 Pro.
--
-- Layout: each player's half is described once, as the bottom half of the screen ("my" half).
-- The opponent's half is the same layout turned 180 degrees around the screen's centre, so it
-- reads correctly from across the table. Life totals are drawn from filled rectangles
-- (seven-segment style) because the host cannot rotate font text.

local W, H = 480, 800
local START = 20
local SAVE_FILE = 'life.txt'

local life = { START, START }   -- [1] = me (bottom), [2] = opponent (top, turned)
local ERR = nil
local reset_armed = false       -- fallback "tap again to confirm" when there is no dialog

------------------------------------------------------------------ layout (bottom half, unturned)

local HALF_Y = 440              -- my half: y 440..800; opponent: y 0..360; reset strip between
local MARGIN = 10
local BTN_W = 110
local BTN_MINUS = { x = MARGIN, y = HALF_Y + MARGIN, w = BTN_W, h = H - HALF_Y - 2 * MARGIN }
local BTN_PLUS = { x = W - MARGIN - BTN_W, y = HALF_Y + MARGIN, w = BTN_W, h = H - HALF_Y - 2 * MARGIN }
local NUM_BOX = { x = BTN_MINUS.x + BTN_W + 10, y = HALF_Y + MARGIN,
                  w = W - 2 * (MARGIN + BTN_W + 10), h = H - HALF_Y - 2 * MARGIN }
local BTN_RESET = { x = 160, y = 370, w = 160, h = 60 }   -- in the middle strip, never turned

------------------------------------------------------------------ drawing helpers

-- a filled rectangle, turned 180 degrees about the screen's centre when `turned`
local function block(gg, x, y, w, h, turned)
  if turned then x, y = W - x - w, H - y - h end
  gg:rect(x, y, w, h, { fill = true })
end

-- an outlined rectangle (buttons), turned the same way
local function frame(gg, r, turned)
  local x, y = r.x, r.y
  if turned then x, y = W - x - r.w, H - y - r.h end
  gg:rect(x, y, r.w, r.h, { line_width = 3 })
end

-- seven-segment digits: a top, b upper right, c lower right, d bottom, e lower left,
-- f upper left, g middle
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
  local segs = SEGMENTS[ch]
  if not segs then return end
  for s in segs:gmatch('.') do
    local sx, sy, sw, sh = segment_rect(s, x, y, w, h, t)
    block(gg, sx, sy, sw, sh, turned)
  end
end

local MAX_DIGIT_H = 180

-- size of a digit so that `n` characters fit in the box: width = h/2, gap = h*0.15
local function digit_size(n, box)
  local h = math.min(MAX_DIGIT_H, box.h - 20, (box.w - 10) * 20 // (n * 10 + (n - 1) * 3))
  local w = h // 2
  local gap = h * 15 // 100
  local t = math.max(6, h // 9)
  return w, h, gap, t
end

-- a whole number centred in the box (box in unturned coordinates)
local function draw_number(gg, n, box, turned)
  local s = tostring(n)
  local w, h, gap, t = digit_size(#s, box)
  local total = #s * w + (#s - 1) * gap
  local x = box.x + (box.w - total) // 2
  local y = box.y + (box.h - h) // 2
  for i = 1, #s do
    draw_char(gg, s:sub(i, i), x + (i - 1) * (w + gap), y, w, h, t, turned)
  end
end

-- a plus or minus sign centred in a button
local SIGN_LEN, SIGN_T = 60, 12
local function draw_sign(gg, r, plus, turned)
  local cx, cy = r.x + r.w // 2, r.y + r.h // 2
  block(gg, cx - SIGN_LEN // 2, cy - SIGN_T // 2, SIGN_LEN, SIGN_T, turned)
  if plus then block(gg, cx - SIGN_T // 2, cy - SIGN_LEN // 2, SIGN_T, SIGN_LEN, turned) end
end

local function draw_half(gg, p)
  local turned = (p == 2)
  frame(gg, BTN_MINUS, turned)
  frame(gg, BTN_PLUS, turned)
  draw_sign(gg, BTN_MINUS, false, turned)
  draw_sign(gg, BTN_PLUS, true, turned)
  draw_number(gg, life[p], NUM_BOX, turned)
end

local function text_centred(gg, s, r, fname)
  local f = nil
  pcall(function() f = ctx.fonts[fname] end)
  local tw, lh = #s * 14, 30
  pcall(function() tw = f:measure(s) end)
  pcall(function() lh = f.line_height end)
  gg:text(r.x + (r.w - tw) // 2, r.y + (r.h - lh) // 2, s, { font = f })
end

------------------------------------------------------------------ state

local function save()
  pcall(function() ctx.storage:write(SAVE_FILE, 'p1=' .. life[1] .. '\np2=' .. life[2] .. '\n') end)
end

local function load()
  local ok, s = pcall(function() return ctx.storage:read(SAVE_FILE) end)
  if not ok or type(s) ~= 'string' then return end
  local p1, p2 = s:match('p1=(%-?%d+)'), s:match('p2=(%-?%d+)')
  if p1 then life[1] = tonumber(p1) end
  if p2 then life[2] = tonumber(p2) end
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

------------------------------------------------------------------ input

local function inside(r, x, y)
  return x >= r.x and x < r.x + r.w and y >= r.y and y < r.y + r.h
end

local function tap(x, y)
  if inside(BTN_RESET, x, y) then ask_reset(); return end
  local p = 1
  if y < H // 2 then p, x, y = 2, W - x, H - y end   -- the opponent's half: turn the tap back
  if inside(BTN_PLUS, x, y) then change(p, 1)
  elseif inside(BTN_MINUS, x, y) then change(p, -1)
  else reset_armed = false end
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

function on_draw(c, gg)
  if not gg then return end
  local ok, e = pcall(function()
    gg:clear(0)
    draw_half(gg, 2)
    draw_half(gg, 1)
    gg:line(0, 365, W, 365)
    gg:line(0, 435, W, 435)
    frame(gg, BTN_RESET, false)
    text_centred(gg, reset_armed and 'Sure?' or 'Reset', BTN_RESET, 'large')
    if ERR then gg:text(8, HALF_Y - 30, 'ERR ' .. ERR:sub(1, 40), { font = ctx.fonts.small }) end
  end)
  if not ok then pcall(function() gg:text(8, H // 2 - 10, 'draw ERR ' .. tostring(e):sub(1, 40)) end) end
end

function on_input(c, ev)
  ERR = nil
  local handled = true
  local ok, e = pcall(function()
    if type(ev) ~= 'table' then return end
    if ev.type == 'pointer' and ev.phase == 'up' then
      tap(ev.x or 0, ev.y or 0)
    elseif ev.type == 'key' then
      if ev.key == 'back' then handled = false; return end   -- the host offers to leave
      if not key_accepted(ev) then return end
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
end

function on_leave()
  save()
end

if rawget(_G, '__TEST') then
  __TEST.api = {
    life = function() return life[1], life[2] end,
    set = function(a, b) life[1], life[2] = a, b end,
    layout = { minus = BTN_MINUS, plus = BTN_PLUS, num = NUM_BOX, reset = BTN_RESET },
    digit_size = digit_size,
  }
end
