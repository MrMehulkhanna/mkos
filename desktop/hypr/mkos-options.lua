-- Choices made in Settings > Windows and Settings > Touchpad, applied every
-- time this config is read, so they survive a sign-out and a reload.
-- Settings writes them to ~/.config/quickshell/settings.json; the ones never
-- touched there keep the values from hyprland.lua.
local function saved()
    local f = io.open((os.getenv("HOME") or "") .. "/.config/quickshell/settings.json", "r")
    if not f then return "" end
    local s = f:read("*a"); f:close()
    return s
end
local json = saved()

-- a number in a sane range, or nil
local function num(key, lo, hi)
    local v = tonumber(json:match('"' .. key .. '"%s*:%s*(%-?[%d%.]+)'))
    if v and v >= lo and v <= hi then return v end
end
local function int(key, lo, hi)
    local v = num(key, lo, hi)
    return v and math.floor(v + 0.5)
end
local function bool(key)
    local v = json:match('"' .. key .. '"%s*:%s*(%a+)')
    if v == "true" then return true elseif v == "false" then return false end
end

local general = { gaps_in = int("general:gaps_in", 0, 60), gaps_out = int("general:gaps_out", 0, 100),
                  border_size = int("general:border_size", 0, 20) }
if next(general) then hl.config({ general = general }) end

local deco = { rounding = int("decoration:rounding", 0, 60), active_opacity = num("decoration:active_opacity", 0.3, 1) }
local blur = bool("decoration:blur:enabled")
if blur ~= nil then deco.blur = { enabled = blur } end
if next(deco) then hl.config({ decoration = deco }) end

local anim = bool("animations:enabled")
if anim ~= nil then hl.config({ animations = { enabled = anim } }) end
if bool("focusFollowsMouse") then hl.config({ input = { follow_mouse = 1 } }) end

-- Swipes. "unset" takes one away again; Settings calls mkos_gestures(true|false).
local function run(cmd) return function() hl.dispatch(hl.dsp.exec_cmd(cmd)) end end
local swipes = {
    { 3, "horizontal", "workspace" },                                 -- follows the fingers 1:1
    { 3, "up",         run("quickshell ipc call shell toggle ws") },  -- overview (Win+Tab)
    { 3, "down",       run("mkos-win show-desktop") },                -- show desktop (Win+D)
    { 4, "up",         run("quickshell ipc call shell toggle cc") },  -- Action Center (Win+A)
    { 4, "horizontal", "workspace" },
}
-- No swipe-down for voice typing: on a large touchpad a resting palm plus
-- fingers registered as a 4-finger swipe and started dictation by itself.
-- Super+H still starts it on purpose.
local active = false
function mkos_gestures(on)
    if on == active then return end
    for _, g in ipairs(swipes) do
        hl.gesture({ fingers = g[1], direction = g[2], action = on and g[3] or "unset" })
    end
    active = on
end
mkos_gestures(bool("touchGestures") ~= false)
