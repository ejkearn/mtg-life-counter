# MTG Life Counter: InkApp for the Xteink X4 Pro

## Goal (v1)
A very simple two-player life counter:
- Two life totals, each starting at 20
- A **+** and a **−** button for each player
- One **Reset** button that sets both totals back to 20
- The opponent's half is turned 180° so it faces them across the table

## Platform
- **Target:** the stock XTOS "Licorice" firmware's built-in InkApp host. No custom firmware or flashing needed.
- **Language:** Lua (the device runs Lua 5.5).
- **Reference:** [omer-faruq-xteink/touch-licorice-apps](https://github.com/omer-faruq-xteink/touch-licorice-apps). Its app API is unofficial and was reverse-engineered from the firmware, so we copy its patterns and packaging tool. API notes: `touch-licorice-apps/docs/firmware-notes.md`.

## Known API facts (from the reference repo)
- Screen: **480×800 portrait**
- `g` (the drawing handle) is passed only to `on_draw(ctx, g)`. Call every `ctx.*` function colon-style (`ctx.dialog:confirm(...)`).
- Touch events: `type = "pointer"`, `phase = "up"`, `gesture = "tap"`, `x`, `y`
- Side keys: `type = "key"` for `back down left ok right up`. One press sends several events, so ignore the same key again within ~250 ms.
- `g:rect(x, y, w, h, {fill = true})` draws solid black, and any text under it disappears. Draw buttons as outlines.
- Text can't be rotated. Only the whole screen can turn (`ctx.screen:set_orientation`, API 2.18+).
- The built-in fonts are at most ~30 px tall (`ctx.fonts.large`).
- There's no reliable full refresh: `ctx.defer_full_refresh(0)` didn't trigger one in the reference tests.
- About 1,000 draw commands per screen at most
- Saving data: `ctx.state` + `ctx.save_state()`. Confirm dialog: `ctx.dialog:confirm({title, text}, fn)`.
- `xtpack.py` has the device key built in, so no firmware dump is needed.

## Phase 0: Setup
- [x] Clone `touch-licorice-apps` to use as a reference and for its `xtpack.py` packaging script
- [x] Install Python 3.15, then `pip install lupa cryptography pillow`. lupa runs Lua 5.5 for offline tests.
- [x] Check that a reference app (Lights Out) packs successfully
- [x] On the device: Settings → About → tap "Model" 10 times to unlock the hidden **Ink App** menu (it shows no message)
- [x] Firmware build: **26121707**, newer than the reference repo's latest tested build (26120902). The packer's built-in key still works: Lights Out installed and ran.

## Phase 1: Skeleton app
- [x] Create `apps/lifecounter/` containing:
  - `manifest.json` with `"api": "2.0"` and `"permissions": []`
  - `index.lua` with `on_load`, `on_draw`, `on_input` and `on_leave`, each wrapped in `pcall` so errors show on screen
- [x] Build it with `python touch-licorice-apps/xtpack.py apps/lifecounter` → `lifecounter.xtapp`
- [x] Install it (USB mode → copy to the SD card root → All Files → tap → Install) and check that it launches and draws "Hello"

Device facts from the Hello app: API **2.42**, screen 480×800, `set_orientation` present, filled blocks draw solid, taps arrive in screen coordinates (corners ≈ 30..470 × 20..787), side key "down" sends `key=down phase=down`.

## Phase 2: Drawn digits and layout
The life totals for **both** players are drawn from filled rectangles rather than font text: one shared, seven-segment style digit design used by both halves.
- [x] `draw_digit(g, d, x, y, size, flipped)`: a table of segment rectangles per digit (0–9 and a minus sign), drawn at any size
- [x] Turned 180° for the opponent: map each rectangle `(x, y, w, h)` inside a box to `(bx + bw - (x - bx) - w, by + bh - (y - by) - h)`
- [x] `draw_number(g, n, box, flipped)` centres the number (including negatives and 3-digit totals) inside its box
- [x] The + and − symbols are also drawn rectangles, so they read the same from either side
- [x] Check the number size and segment thickness on the device

```
+----------------------+
|    [+]   0Z   [-]    |   Opponent (top half, turned 180°)
|----------------------|
|       [ RESET ]      |
|----------------------|
|    [-]   20   [+]    |   You (bottom half)
+----------------------+
```
- [x] Big tap targets for + and − (finger-sized), drawn as outlined boxes
- [x] Keep all button rectangles in one table so drawing and hit-testing use the same coordinates
- [x] Turning the opponent's half 180° swaps its + and − sides, so on their side + is on their right

## Phase 3: Logic
- [x] State: `life = {20, 20}`
- [x] On a touch `up` event: hit-test the buttons → adjust life → `ctx:invalidate()` / redraw
- [x] Reset asks for confirmation with `ctx.dialog:confirm`, then sets both totals to 20
- [x] Allow negative life (that's legal in MTG), with no upper limit (draw up to 3 digits plus a sign)
- [x] Optional: side keys up/down change your life

## Phase 4: E-ink polish
- [x] Redraw only on change. Large black areas ghost, so keep segments reasonably thin.
- [x] Ghosting checked on the device: not noticeable, so no workaround needed
- [x] Check that taps respond quickly enough
- [x] Save totals in `ctx.state` + `ctx.save_state()` so they survive leaving the app

## Phase 5: Test & ship
- [x] Offline Lua test (lupa): simulate taps → check life values, reset, the 180° digit layout and hit-testing
- [x] Run the Lua 5.5 lint (`python touch-licorice-apps/tools/lualint55.py`) before each build
- [x] Test on the device: every button, reset, leaving and re-entering the app
- [x] A 96×96 black-on-white `icon.png` (done in v3)

**v1 status (2026-12-18):** works on the device (firmware 26121707). Both halves read correctly, taps update in under a second, Reset confirms, side keys work, totals survive leaving the app, and ghosting isn't noticeable.

## v2: Options page and ±5 buttons
- [x] **Options** button in the middle strip opens a full-screen Options page (Done or Back returns)
  - **Opponent's total:** Faces them (turned 180°) / Faces me (upright)
  - **Screen:** Portrait / Landscape (host rotation via `ctx.screen:set_orientation`; halves side by side, buttons in a row under each total)
  - Options are saved with the totals and applied on load
- [x] Four buttons per player: −5, −1, +1, +5. ±1 show a small sign; ±5 show drawn "+5" / "−5" labels.
- [x] Offline tests cover all four layouts, the options page, and saving
- [x] Tested on the device: all buttons in all four layouts, landscape taps, labels, options saved

## v3: Icon, starting life, 4 players
- [x] App icon: "XT" over "MTG" (`tools/make_icon.py` → `apps/lifecounter/icon.png`)
- [x] Options: **Players** 2 / 4, **Starting life** 20 / 25 / 30 / 40, **Totals face** Each player / Same way, **Screen** Portrait / Landscape
- [x] A new starting life applies at the next Reset, or at once while no total has changed
- [x] 4 players: a 2×2 grid (layout A, `tools/mockup_4p.py`), two players at each long side; with "Same way" all four are upright
- [x] One model for every layout: each player has a screen area and a side it faces; drawing and taps turn through the same function
- [x] Offline tests: all 8 layouts (each button, facing direction, drawing), options, saving, old save files
- [x] Tested on the device: icon, 4-player in both orientations and facings, button sizes, starting life
- [x] Re-checked 2-player mode on the device after the layout rework

## v4: Readable orientation
- [x] Seven-segment digits look the same upside down (2, 5, 8, 0), so a turned total was hard to spot. Compared three fixes (`tools/mockup_orientation.py`); chose **B: a 5x7 pixel font** whose digits look different upside down
- [x] Totals and ±5 labels use the pixel font in every layout; each glyph row is drawn as runs (≤245 draw commands on the busiest screen)
- [x] Tested on the device: turned totals are obvious at a glance, totals readable in every layout

## v5: History
- [x] **History** button in the middle strip (now Reset / History / Options; the strip is 56 px instead of 80, buttons 40 px tall)
- [x] History page: each player's changes in their own area, facing them, in tiny pixel text (2 px): oldest at the top (the starting total, a rule, then "change | total" lines down to the newest); a long list leaves off its oldest lines so the newest stay in view. Fits ~15 lines per player in 2-player mode and ~9 in 4-player mode (`tools/mockup_history.py`)
- [x] Taps on the same player combine while they come within **1 s** of each other; a change to another player or any other tap closes the entry; an entry that nets to zero disappears
- [x] Reset clears the history; up to 30 entries per player are kept and saved
- [x] Draw budget: glyphs are drawn as merged rectangles (≈5 per digit); the history stops before its share of the limit (≤819 commands on the heaviest screen)
- [x] Tested on the device: combining taps, the 1 s window, tiny text readability, history in 4-player and landscape, Reset, saving
- [x] Changing the number of players (2 ⇄ 4) starts a new game: every total back to the starting life, history cleared
- [x] Tested on the device: history reads top to bottom (oldest first), and changing players resets

## v6: Storm and mana counters
- [x] **Counters** button in the middle strip: Reset / History / Counters / Options (a label that doesn't fit its button falls back to the small font)
- [x] Counters page, upright like Options: one shared **Storm** count and one shared **mana pool per colour** (W U B R G C, letters in circles), each with − / count / +; counts never go below 0
- [x] **Clear mana** empties the mana; **New turn** zeros storm and mana; **Reset** and changing the number of players zero them too; saved with everything else
- [x] Done or Back returns to the counter; side keys do nothing on the page
- [x] Tested on the device: every button, the circles round the mana letters, strip labels fit, landscape

## Later ideas
- **Dark mode** (to be designed). Device limits from the reference notes: the host draws font text black even when asked for white, and large black areas ghost on e-ink. So white would have to come from a stretched 1x1 white JPEG (`ctx.image:decode` + `g:image`), and the strip's labels (Reset / History / Options) would need the pixel font too. Try ghosting on the device early.
- Long-press for bigger changes
- Poison counters, commander damage
- Dice roll / coin flip
