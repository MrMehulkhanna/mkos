-- Drag a window to the edge of the screen and it snaps there, as on Windows:
--   left / right edge  → half the screen        corners → a quarter
--   top edge           → maximised
-- A window dragged away from its place goes back to the size (or into the
-- tiles) it had before. Works with Super + drag and with dragging a window by
-- its own title bar. Settings > Windows > "Snap at the screen edges" turns it off.
local EDGE, CORNER, MIN_DRAG = 4, 0.18, 40   -- px, share of the height, px
local press, timer                            -- the drag in progress
local before = {}                             -- window address → place before it was snapped

local function wanted()
    local f = io.open((os.getenv("HOME") or "") .. "/.config/quickshell/settings.json", "r")
    if not f then return true end
    local s = f:read("*a"); f:close()
    return not s:find('"edgeSnap"%s*:%s*false')
end

local function shell(zone, mon)
    hl.exec_cmd("quickshell ipc call snap place '" .. zone .. "' '" .. (mon or "") .. "'")
end

local function rect(m)
    local w, h = m.width / m.scale, m.height / m.scale
    if (m.transform or 0) % 2 == 1 then w, h = h, w end
    return m.x, m.y, w, h
end

-- Is this point on one of the screens?
local function on_screen(px, py)
    for _, m in ipairs(hl.get_monitors()) do
        local x, y, w, h = rect(m)
        if px >= x and px < x + w and py >= y and py < y + h then return true end
    end
    return false
end

-- Which place the pointer asks for. An edge that touches another screen is
-- not an edge: the window is on its way there.
local function zone_at(c)
    local m = hl.get_monitor_at_cursor()
    if not m then return nil end
    local mx, my, w, h = rect(m)
    local x, y, far = c.x - mx, c.y - my, 3 * EDGE
    local side = (x <= EDGE and not on_screen(c.x - far, c.y) and "left")
              or (x >= w - 1 - EDGE and not on_screen(c.x + far, c.y) and "right")
    if side then
        if y < h * CORNER then return "top" .. side, m end
        if y > h * (1 - CORNER) then return "bottom" .. side, m end
        return side, m
    end
    if y <= EDGE and not on_screen(c.x, c.y - far) then return "max", m end
end

-- Is the window itself being moved? (not: text selected, a slider pulled, a
-- border dragged to resize it). A tile floats for as long as it is dragged.
local function dragged(p, w, c)
    if math.abs(c.x - p.cx) + math.abs(c.y - p.cy) < MIN_DRAG then return false end
    if p.tiled then return w.floating end
    return w.size.x == p.w and w.size.y == p.h and (w.at.x ~= p.x or w.at.y ~= p.y)
end

local function look()
    if not press then return end
    local c, w = hl.get_cursor_pos(), hl.get_active_window()
    local p = c and w and press.windows[w.address]
    if not p or w.fullscreen ~= 0 then return end
    p.cx, p.cy = press.cx, press.cy
    p.dragged = p.dragged or dragged(p, w, c)
    local zone, m
    if p.dragged then zone, m = zone_at(c) end
    if zone ~= press.zone then
        press.zone = zone
        shell(zone or "", m and m.name)
    end
    return p, w, c
end

-- The button goes down. The click may only now be giving the window its focus,
-- so remember where every window is and see later which one moves.
hl.bind("mouse:272", function()
    local c = hl.get_cursor_pos()
    press = nil
    if timer then timer:set_enabled(false); timer = nil end
    if not c or not wanted() then return end
    press = { cx = c.x, cy = c.y, windows = {} }
    for _, w in ipairs(hl.get_windows()) do
        press.windows[w.address] = { address = w.address, tiled = not w.floating,
                                     x = w.at.x, y = w.at.y, w = w.size.x, h = w.size.y }
    end
    timer = hl.timer(look, { timeout = 50, type = "repeat" })
end, { ignore_mods = true, non_consuming = true, transparent = true })

hl.bind("mouse:272", function()
    if timer then timer:set_enabled(false); timer = nil end
    local p, w, c = look()
    local zone = press and press.zone
    press = nil
    if zone then shell("", "") end
    if not p or not p.dragged then return end
    local at, b = "address:" .. p.address, before[p.address]
    -- tiled or resized since it was snapped: that place no longer counts
    if b and (p.tiled or math.abs(b.sw - p.w) > 2 or math.abs(b.sh - p.h) > 2) then b = nil end
    before[p.address] = nil
    if zone then
        if zone ~= "max" then b = b or { tiled = p.tiled, w = p.w, h = p.h } end
        -- a moment later: Hyprland first puts a dragged tile back into the tiles
        hl.timer(function() hl.exec_cmd("mkos-win snap " .. zone .. " " .. p.address) end,
                 { timeout = 80, type = "oneshot" })
        if zone ~= "max" then
            hl.timer(function()
                local n = hl.get_window(at)
                if n and n.floating then b.sw, b.sh = n.size.x, n.size.y; before[p.address] = b end
            end, { timeout = 700, type = "oneshot" })
        end
    elseif b and b.tiled then
        hl.dispatch(hl.dsp.window.float({ action = "disable", window = at }))
    elseif b then
        -- its old size, still under the pointer
        local share = math.max(0, math.min(1, (c.x - w.at.x) / w.size.x))
        hl.dispatch(hl.dsp.window.resize({ x = b.w, y = b.h, window = at }))
        hl.dispatch(hl.dsp.window.move({ x = math.floor(c.x - share * b.w), y = w.at.y, window = at }))
    end
end, { ignore_mods = true, non_consuming = true, transparent = true, release = true })

-- A window opened while another one sits snapped on a side would lie under it:
-- let the two share the screen instead.
hl.on("window.open", function(w)
    if not w or w.floating or not wanted() then return end
    local at, ws = w.address, w.workspace and w.workspace.id
    for _, o in ipairs(hl.get_windows()) do
        if o.floating and o.address ~= at and o.workspace and o.workspace.id == ws then
            hl.timer(function() hl.exec_cmd("mkos-win join " .. at) end, { timeout = 120, type = "oneshot" })
            return
        end
    end
end)

hl.on("window.close", function(w) if w then before[w.address] = nil end end)
