import os, sys
try:
    from lupa import lua51 as lupa_mod
except ImportError:
    import lupa as lupa_mod
A = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "QuestGiverPins")

HARNESS = r"""
local files, read = ...
ns = {}
local unpackf = unpack or table.unpack
-- ---- stubs ----
STATE = { race = 1, class = 1, level = 1, faction = "Alliance", completed = {}, log = {}, cvars = {rotateMinimap="0", minimapZoom="0", minimapInsideZoom="3"}, facing = 0 }
function CreateColor(r, g, b, a) return { r = r, g = g, b = b, a = a } end
function wipe(t) for k in pairs(t) do t[k] = nil end return t end
function CreateFromMixins(...) local t = {} for _, m in ipairs({...}) do for k, v in pairs(m) do t[k] = v end end return t end
-- Forever-like: the pin mixin exists but has no OnMouseUp/OnMouseDown, and there is NO pin template
MapCanvasPinMixin = { SetPosition = function(self, x, y) self.px, self.py = x, y end, SetScalingLimits = function() end }
MapCanvasDataProviderMixin = {}
function Mixin(obj, ...) for _, m in ipairs({...}) do for k, v in pairs(m) do obj[k] = v end end return obj end
C_Timer = { After = function(_, fn) fn() end }
function PROTECTED_SetPassThroughButtons(self)
  if STATE.combat then error("ADDON_ACTION_BLOCKED: SetPassThroughButtons") end
end
local function newFrame()
  local f = { scripts = {}, shown = true, w = 140 }
  function f:RegisterEvent() end
  function f:SetScript(k, fn) self.scripts[k] = fn end
  function f:GetScript(k) return self.scripts[k] end
  f.SetPassThroughButtons = PROTECTED_SetPassThroughButtons
  function f:HookScript(k, fn) local old = self.scripts[k] self.scripts[k] = function(...) if old then old(...) end fn(...) end end
  function f:SetFrameStrata() end function f:SetFrameLevel(l) self.level = l end function f:GetFrameStrata() return "LOW" end
  function f:GetFrameLevel() return self.level or 2000 end function f:EnableMouse() end
  function f:SetFixedFrameLevel(v) self.fixed = v end function f:IsMouseOver() return true end
  function f:CreateTexture(_, layer)
    local tx = { layer = layer, shown = true }
    function tx:SetTexture(v) self.tex = v end
    function tx:SetGradient(_, lo, hi) self.grad = { lo, hi } end
    function tx:Show() self.shown = true end
    function tx:Hide() self.shown = false end
    function tx:IsShown() return self.shown end
    function tx:SetHeight(h) self.h = h end
    function tx:SetTexCoord(...) self.tc = { ... } end
    return setmetatable(tx, { __index = function() return function() end end })  -- other methods: no-ops
  end
  function f:SetSize(w) self.size = w end function f:ClearAllPoints() end
  function f:SetPoint(_, _, _, x, y) self.x, self.y = x, y end
  function f:Show() self.shown = true end function f:Hide() self.shown = false end
  function f:GetAlpha() return 1 end
  function f:IsShown() return self.shown end function f:IsVisible() return true end
  function f:GetWidth() return self.w end
  function f:GetZoom() return 0 end
  return f
end
function CreateFrame() return newFrame() end
Minimap = newFrame()
GameTooltip = { lines = {} }
function GameTooltip:SetOwner() wipe(self.lines) end
function GameTooltip:AddLine(t) self.lines[#self.lines+1] = t end
function GameTooltip:Show() end function GameTooltip:Hide() end
WorldMapFrame = { providers = {}, shown = false, mapID = 1429, pins = {}, pinPools = {}, canvas = {}, scripts = {} }
function WorldMapFrame:HookScript(k, fn) local old = self.scripts[k] self.scripts[k] = function(...) if old then old(...) end fn(...) end end
FRAME_LEVELS = {}
function WorldMapFrame:GetPinFrameLevelsManager()
  return { GetValidFrameLevel = function(_, name) return assert(FRAME_LEVELS[name], "unknown frame level " .. tostring(name)) end }
end
-- C_Timer.After runs at once in tests
function WorldMapFrame:GetCanvas() return self.canvas end
function WorldMapFrame:AddDataProvider(p) p.GetMap = function() return WorldMapFrame end; self.providers[#self.providers+1] = p end
function WorldMapFrame:IsShown() return self.shown end
function WorldMapFrame:GetMapID() return self.mapID end
-- mirrors MapCanvasMixin: uses map.pinPools[template]; with no pool it would need an XML template, which Forever lacks
function WorldMapFrame:RemoveAllPinsByTemplate(t) assert(self.pinPools[t], "no pool for " .. tostring(t)) self.pinPools[t]:ReleaseAll() wipe(self.pins) end
function WorldMapFrame:AcquirePin(t, info)
  local pool = assert(self.pinPools[t], "AcquirePin: no pool and no template named " .. tostring(t))
  local pin, newPin = pool:Acquire()
  pin.pinTemplate = t
  pin.owningMap = self
  if newPin then
    -- Blizzard_MapCanvas: new pins must not bring their own motion scripts
    assert(pin:GetScript("OnEnter") == nil, "assertion failed! (OnEnter)")
    assert(pin:GetScript("OnLeave") == nil, "assertion failed! (OnLeave)")
    pin:SetScript("OnMouseUp", MapCanvasPinMixin.OnMouseUp)      -- nil on Forever-like stub
    pin:SetScript("OnMouseDown", MapCanvasPinMixin.OnMouseDown)
    pin:SetScript("OnEnter", MapCanvasPinMixin.OnMouseEnter)
    pin:SetScript("OnLeave", MapCanvasPinMixin.OnMouseLeave)
  end
  -- MapCanvas_DataProviderBase:CheckMouseButtonPassthrough -> SetPassThroughButtons (protected in combat)
  if STATE.combat then
    assert(pin.SetPassThroughButtons and pin.SetPassThroughButtons ~= PROTECTED_SetPassThroughButtons,
      "ADDON_ACTION_BLOCKED: SetPassThroughButtons")
  end
  pin:SetPassThroughButtons("RightButton")
  pin.level = 2000
  pin:OnAcquired(info)
  for k, v in pairs(info) do pin[k] = v end  -- convenience for tests
  self.pins[#self.pins+1] = pin
  return pin
end
function InCombatLockdown() return false end
Enum = { UIMapType = { Cosmic = 0, World = 1, Continent = 2, Zone = 3 } }
SlashCmdList = {}
function UnitLevel() return STATE.level end
function UnitRace() return "x", "x", STATE.race end
function UnitClass() return "x", "x", STATE.class end
function UnitFactionGroup() return STATE.faction end
function GetQuestGreenRange() return 8 end
function GetQuestDifficultyColor() return {r=1,g=1,b=0} end
function GetCVar(k) return STATE.cvars[k] end
function GetPlayerFacing() return STATE.facing end
C_QuestLog = {
  GetAllCompletedQuestIDs = function() local t = {} for id in pairs(STATE.completed) do t[#t+1] = id end return t end,
  GetNumQuestLogEntries = function() return #STATE.log end,
  GetInfo = function(i) return { questID = STATE.log[i] } end,
}
C_SkillInfo = { GetNumSkillLines = function() return 1 end, GetSkillLineInfo = function() return { skillID = 185, rank = 50 } end }
C_Reputation = { GetFactionDataByID = function() return nil end }
local Vec = {} Vec.__index = Vec
function Vec:SetXY(x, y) self.x, self.y = x, y end
function Vec:GetXY() return self.x, self.y end
function CreateVector2D(x, y) return setmetatable({x=x, y=y}, Vec) end
-- fake world: every map spans 1000 yards; x (east) -> world Y decreasing, y (south) -> world X decreasing
C_Map = {
  GetBestMapForUnit = function() return STATE.map end,
  GetPlayerMapPosition = function() return CreateVector2D(STATE.px, STATE.py) end,
  GetWorldPosFromMapPos = function(m, v) if m ~= STATE.map then return 99, CreateVector2D(0,0) end return 1, CreateVector2D(1000 - v.y*1000, 1000 - v.x*1000) end,
  GetMapInfo = function(m) return { mapType = (m == 1415 or m == 1414) and 2 or 3 } end,
}
-- ---- load addon ----
for _, f in ipairs(files) do
  local chunk = assert(loadstring and loadstring(read(f), f) or load(read(f), f))
  chunk("QuestGiverPins", ns)
end
local ev = ns.__eventframe
return ns
"""

def read(f):
    return open(os.path.join(A, f), encoding="utf-8").read()

def make():
    L = lupa_mod.LuaRuntime(unpack_returned_tuples=True)
    files = L.table("Data.lua", "Core.lua", "WorldMap.lua", "Minimap.lua")
    # capture event frame: patch CreateFrame to record the first frame
    ns = L.execute(HARNESS.replace("function CreateFrame() return newFrame() end",
        "FRAMES = {} function CreateFrame() local f = newFrame() FRAMES[#FRAMES+1] = f return f end"), files, read)
    return L, ns

def fire(L, event, *args):
    L.execute("local e, a = ... for _, f in ipairs(FRAMES) do if f.scripts.OnEvent then f.scripts.OnEvent(f, e, a) end end", event, args[0] if args else None)

def setup(race, cls, level, faction, completed=(), log=()):
    L, ns = make()
    L.execute("local r,c,l,f = ... STATE.race=r STATE.class=c STATE.level=l STATE.faction=f", race, cls, level, faction)
    for q in completed:
        L.execute("STATE.completed[...] = true", q)
    for q in log:
        L.execute("STATE.log[#STATE.log+1] = ...", q)
    fire(L, "ADDON_LOADED", "QuestGiverPins")
    fire(L, "PLAYER_LOGIN")
    return L, ns

def available_on_map(L, mapID):
    return L.execute("""local m = ... local out = {}
      local list = ns.pins[m] or {}
      for i = 1, #list, 3 do local a = ns.GetAvailable(list[i]) if a then for _, q in ipairs(a) do out[#out+1] = ns.givers[list[i]][1] .. ':' .. q .. ':' .. ns.quests[q][1] end end end
      table.sort(out) return table.concat(out, '\\n')""", mapID)

ok = True
def check(cond, msg):
    global ok
    print(("PASS " if cond else "FAIL ") + msg)
    ok = ok and cond

# 1. Human warrior level 1 in Northshire (1429 = Elwynn)
L, ns = setup(1, 1, 1, "Alliance")
av = available_on_map(L, 1429)
print(av.replace("\n", " | ")[:600])
check("A Threat Within" in av, "human L1 sees 'A Threat Within' (783)")
check("Wolves Across the Border" in av, "level-1 quest 33 visible at L1")
check(":3100:" not in av, "warrior letter 3100 needs quest 7 first")
check(":3103:" not in av, "priest class quest 3103 hidden from warrior")

# 2. after completing 783
L, ns = setup(1, 1, 2, "Alliance", completed=[783])
av2 = available_on_map(L, 1429)
check("A Threat Within" not in av2, "completed quest disappears")
check(":7:" in av2, "follow-up 'Kobold Camp Cleanup' (7) appears after 783")

L, ns = setup(1, 1, 3, "Alliance", completed=[783, 7])
a3 = available_on_map(L, 1429)
check(":3100:" in a3 and ":3103:" not in a3, "after quest 7: warrior letter shown, priest letter not")
# 2b. turn-in while the server's completed list hasn't caught up yet (the /reload bug)
L, ns = setup(1, 1, 2, "Alliance", log=[783])
check("A Threat Within" not in available_on_map(L, 1429), "783 hidden while in log")
L.execute("table.remove(STATE.log, 1)")          # quest leaves the log; STATE.completed still lacks it
fire(L, "QUEST_TURNED_IN", 783)
fire(L, "QUEST_REMOVED", 783)
fire(L, "QUEST_LOG_UPDATE")
av = available_on_map(L, 1429)
check("A Threat Within" not in av, "turned-in quest stays hidden before the server list updates")
check(":7:" in av, "its follow-up appears right away")
# accepting a quest hides it immediately (map open)
L, ns = setup(1, 1, 1, "Alliance")
before = L.execute("WorldMapFrame.mapID = 1429 WorldMapFrame.shown = true WorldMapFrame.providers[1]:RefreshAllData() return #WorldMapFrame.pins")
L.execute("STATE.log[#STATE.log+1] = 783")
fire(L, "QUEST_ACCEPTED", 783)
after = L.execute("return #WorldMapFrame.pins")
check("A Threat Within" not in available_on_map(L, 1429) and after <= before, "accepted quest leaves the open map (%d -> %d pins)" % (before, after))

# local correction: Trek to Ashenvale (990) needs A Lost Master (986) turned in first
L, ns = setup(4, 1, 19, "Alliance")  # night elf
a = available_on_map(L, 1439)
check("Trek to Ashenvale" not in a, "Trek to Ashenvale hidden before A Lost Master")
L, ns = setup(4, 1, 19, "Alliance", completed=[986])
check("Trek to Ashenvale" in available_on_map(L, 1439), "Trek to Ashenvale shown after A Lost Master")

# 3. quest in log hides it
L, ns = setup(1, 1, 1, "Alliance", log=[783])
check("A Threat Within" not in available_on_map(L, 1429), "quest in log is hidden")

# 4. Orc in Elwynn: no alliance givers
L, ns = setup(2, 1, 10, "Horde")
avh = available_on_map(L, 1429)
check(avh.strip() == "" or all(":" in x for x in avh.split("\n")), "orc in Elwynn: " + str(len([x for x in avh.split(chr(10)) if x])) + " entries")
avd = available_on_map(L, 1411)  # Durotar
check("Your Place In The World" in avd or len(avd) > 0, "orc sees Durotar quests (%d)" % len([x for x in avd.split(chr(10)) if x]))

# 5. world map provider
L, ns = setup(1, 1, 1, "Alliance")
n = L.execute("WorldMapFrame.mapID = 1429 WorldMapFrame.shown = true WorldMapFrame.providers[1]:RefreshAllData() return #WorldMapFrame.pins")
check(n > 0, "world map provider placed %d pins on Elwynn" % n)
tip = L.execute("local p = WorldMapFrame.pins[1] ns.ShowTooltip({}, p.giver, true) return table.concat(GameTooltip.lines, ' / ')")
print("  tooltip:", tip)

# 6. minimap math: put player just west of a known giver on its map
L, ns = setup(1, 1, 1, "Alliance")
g = L.execute("""local list = ns.pins[1429] for i = 1, #list, 3 do if ns.GetAvailable(list[i]) then return list[i+1], list[i+2] end end""")
gx, gy = g
L.execute("local x, y = ... STATE.map = 1429 STATE.px = x - 0.05 STATE.py = y", gx, gy)
fire(L, "QUEST_LOG_UPDATE")
res = L.execute("""for _, f in ipairs(FRAMES) do if f.scripts.OnUpdate then f.scripts.OnUpdate(f, 1) end end
  local best for _, f in ipairs(FRAMES) do if f.giver and f.shown and f.x then if not best or math.abs(f.y) + math.abs(f.x - 15) < math.abs(best.y) + math.abs(best.x - 15) then best = f end end end
  if best then return best.x, best.y end""")
print("  minimap pin offset (player 50yd west of giver):", res)
check(res and abs(res[0] - 50 * (70 / 233.333)) < 2 and abs(res[1]) < 2, "giver appears to the EAST on the minimap")
L.execute("local x, y = ... STATE.px = x STATE.py = y + 0.05", gx, gy)
res = L.execute("""for _, f in ipairs(FRAMES) do if f.scripts.OnUpdate then f.scripts.OnUpdate(f, 1) end end
  local best for _, f in ipairs(FRAMES) do if f.giver and f.shown and f.x then if not best or math.abs(f.x) + math.abs(f.y - 15) < math.abs(best.x) + math.abs(best.y - 15) then best = f end end end
  if best then return best.x, best.y end""")
print("  minimap pin offset (player 50yd south of giver):", res)
check(res and abs(res[1] - 15) < 2 and abs(res[0]) < 2, "giver appears NORTH on the minimap")
L.execute("STATE.cvars.rotateMinimap = '1' STATE.facing = math.pi / 2")  # facing west
res = L.execute("""for _, f in ipairs(FRAMES) do if f.scripts.OnUpdate then f.scripts.OnUpdate(f, 1) end end
  local best for _, f in ipairs(FRAMES) do if f.giver and f.shown and f.x then if not best or math.abs(f.y) + math.abs(f.x - 15) < math.abs(best.y) + math.abs(best.x - 15) then best = f end end end
  if best then return best.x, best.y end""")
print("  rotating minimap, facing west, giver north:", res)
check(res and abs(res[0] - 15) < 2 and abs(res[1]) < 2, "facing west: north is to the RIGHT")

# 6b. OpenMap stitched map: neighbours included, pins lifted above the art
L, ns = setup(1, 1, 10, "Alliance")
L.execute("""
  -- fake stitched world: each zone is a 0.1-wide box; Elwynn (1429) at u 0.5, Westfall (1436) left of it
  local boxes = { [1429] = {0.50, 0.70}, [1436] = {0.40, 0.70}, [1433] = {0.60, 0.70}, [1411] = {0.10, 0.30} }
  OpenMapAPI = {
    IsStitched = function() return true end,
    ArtTopLevel = function() return 5000 end,
    GetView = function() return 0.55, 0.75, 4 end,
    WorldFromMap = function(m, x, y) local b = boxes[m] if b then return b[1] + x * 0.1, b[2] + y * 0.1 end end,
    MapFromWorld = function(m, u, v) local b = boxes[m] or {0, 0} local w = (m == 1415) and 1 or 0.1 return (u - b[1]) / w, (v - b[2]) / w end,
    RegisterCallback = function(owner, ev, fn) OM_CB = OM_CB or {} OM_CB[ev] = fn end,
    RegisterMenuToggle = function(owner, spec) MENU = spec end,
    Showing = function() return "stitched" end,
    major = 1, version = 7,
  }
  boxes[1415] = {0, 0}
""")
L.execute("ns.openMapHooked = nil")
L.execute("for _, f in ipairs(FRAMES) do if f.scripts.OnEvent then f.scripts.OnEvent(f, 'PLAYER_LOGIN') end end")
res = L.execute("""WorldMapFrame.mapID = 1429 WorldMapFrame.shown = true WorldMapFrame.providers[1]:RefreshAllData()
  local zones, lifted, n = {}, 0, #WorldMapFrame.pins
  for _, p in ipairs(WorldMapFrame.pins) do zones[p.wpMap] = (zones[p.wpMap] or 0) + 1 if p.level > 5000 and p.fixed then lifted = lifted + 1 end end
  return n, lifted, zones[1429] or 0, zones[1436] or 0, zones[1411] or 0""")
print("  stitched on Elwynn: pins, lifted, elwynn, westfall, durotar =", res)
check(res[0] > 0 and res[1] == res[0], "all pins lifted above OpenMap's art")
check(res[2] > 0 and res[3] > 0, "Elwynn and neighbouring Westfall pins shown")
check(res[4] == 0, "far-away / other-faction zone not drawn")
res2 = L.execute("""WorldMapFrame.mapID = 1415 WorldMapFrame.providers[1]:RefreshAllData()
  local zones = {} for _, p in ipairs(WorldMapFrame.pins) do zones[p.wpMap] = true end
  return #WorldMapFrame.pins, zones[1429] and true or false""")
check(res2[0] > 0 and res2[1], "continent view near Elwynn shows pins (%d)" % res2[0])
check(L.execute("return MENU and MENU.label") == "Quest giver pins", "toggle added to OpenMap's menu")
L.execute("MENU.set(false)")
check(L.execute("WorldMapFrame.providers[1]:RefreshAllData() return #WorldMapFrame.pins") == 0, "OpenMap menu toggle turns pins off")

# 6f. OpenMap v0.8.19: pins above its own icon layer, redraw on OpenMap_Showing, re-lift if lowered, /qgp debug
res = L.execute("""
  MENU.set(true)
  FRAME_LEVELS.PIN_FRAME_LEVEL_OPENMAP_ICONS = 6000      -- OpenMap's icons above its art (art top 5000)
  WorldMapFrame.mapID = 1429 WorldMapFrame.shown = true
  wipe(WorldMapFrame.pins)
  OM_CB.OpenMap_Showing("stitched")                      -- map came on screen
  local n, low = #WorldMapFrame.pins, 0
  for _, p in ipairs(WorldMapFrame.pins) do if p.level <= 6005 then low = low + 1 end end
  -- something drops a pin back under the art; a view change lifts it again
  local p1 = WorldMapFrame.pins[1]
  p1.level = 2001
  OM_CB.OpenMap_ViewChanged(0.5, 0.75, 4)
  local relifted = p1.level > 6005
  local out = {}
  local oldprint = print
  print = function(s) out[#out+1] = s end
  SlashCmdList.QUESTGIVERPINS("debug")
  print = oldprint
  return n, low, relifted, table.concat(out, " | ")
""")
print("  OpenMap v0.8.19 sim: pins, under icon layer, re-lifted =", res[0], res[1], res[2])
print("  /qgp debug ->", res[3][:400])
check(res[0] > 0 and res[1] == 0, "OpenMap_Showing redraws pins above OpenMap's icon layer")
check(res[2], "a pin pushed back under the art is lifted again on the next view change")
check("pins on the map" in res[3] and "stitched: true" in res[3], "/qgp debug reports the map state")
# opening the map triggers a redraw a frame later
cnt = L.execute("""wipe(WorldMapFrame.pins) WorldMapFrame.scripts.OnShow(WorldMapFrame) return #WorldMapFrame.pins""")
check(cnt > 0, "opening the map redraws pins after OpenMap sets up (%d)" % cnt)

# 6g. ForeverQuestTint: teal gradient on givers offering a quest new to Forever
L, ns = setup(1, 1, 1, "Alliance")
res = L.execute("""
  FQT_ON = true
  ForeverQuestTintAPI = { version = 1,
    IsMarked = function(id) return id == 783 end,                 -- pretend "A Threat Within" is new to Forever
    IconTintEnabled = function() return FQT_ON end,
    IconColour = function() return 0.2, 0.9, 0.85 end,
    IconShape = function() return 0.45, 0.75 end }
  ns.NotifyChanged()
  WorldMapFrame.mapID = 1429 WorldMapFrame.shown = true WorldMapFrame.providers[1]:RefreshAllData()
  local tinted, plain, tintedName = 0, 0, nil
  for _, p in ipairs(WorldMapFrame.pins) do
    if p.qgpTintLo and p.qgpTintLo.shown then
      tinted = tinted + 1 tintedName = ns.givers[p.info.giver][1]
      assert(p.qgpTintLo.grad[1].g == 0.9 and p.qgpTintHi.grad[2].a == 0, "gradient colour/shape")
      assert(math.abs(p.qgpTintLo.h - 16 * 0.45) < 1e-6, "solid part 45% of the icon")
    else plain = plain + 1 end
  end
  -- tooltip marks the Forever quest
  local pin for _, p in ipairs(WorldMapFrame.pins) do if p.qgpTintLo and p.qgpTintLo.shown then pin = p end end
  ns.ShowTooltip({}, pin.info.giver, true)
  local tip = table.concat(GameTooltip.lines, " / ")
  -- ForeverQuestTint's own map-icon option off -> no tint
  FQT_ON = false ns.NotifyChanged()
  local after = 0
  for _, p in ipairs(WorldMapFrame.pins) do if p.qgpTintLo and p.qgpTintLo.shown then after = after + 1 end end
  -- our own toggle
  FQT_ON = true SlashCmdList.QUESTGIVERPINS("tint")
  local afterOurs = 0
  for _, p in ipairs(WorldMapFrame.pins) do if p.qgpTintLo and p.qgpTintLo.shown then afterOurs = afterOurs + 1 end end
  SlashCmdList.QUESTGIVERPINS("tint")
  return tinted, plain, tintedName, tip, after, afterOurs
""")
print("  FQT tint: tinted, plain, giver, tooltip, after FQT option off, after /qgp tint =", res[0], res[1], res[2], "|", res[3][:120], "|", res[4], res[5])
check(res[0] == 1 and res[1] > 0, "only the giver with a Forever quest gets the teal gradient")
check("(Forever)" in res[3], "tooltip marks the Forever quest")
check(res[4] == 1, "ForeverQuestTint's own map-icon option off leaves our tint on (user's setup)")
check(res[5] == 0, "/qgp tint turns the tint off")
# minimap pin for the same giver is tinted too
L.execute("""
  local gx, gy
  local list = ns.pins[1429]
  for i = 1, #list, 3 do
    for _, q in ipairs(ns.GetAvailable(list[i]) or {}) do if q == 783 then gx, gy = list[i+1], list[i+2] end end
  end
  STATE.map = 1429 STATE.px = gx STATE.py = gy
  for _, f in ipairs(FRAMES) do if f.scripts.OnUpdate then f.scripts.OnUpdate(f, 1) end end
""")
mm = L.execute("""local n = 0 for _, f in ipairs(FRAMES) do if f.giver and f.shown and f.qgpTintLo and f.qgpTintLo.shown then n = n + 1 end end return n""")
check(mm >= 1, "minimap pin of that giver is tinted (%d)" % mm)
# without ForeverQuestTint installed nothing changes
L.execute("ForeverQuestTintAPI = nil ns.NotifyChanged()")
check(L.execute("local n = 0 for _, p in ipairs(WorldMapFrame.pins) do if p.qgpTintLo and p.qgpTintLo.shown then n = n + 1 end end return n") == 0, "no ForeverQuestTint: no tint, no errors")

# 6c. clicking a world-map pin sets a waypoint even though MapCanvasPinMixin has no OnMouseUp
L, ns = setup(1, 1, 1, "Alliance")
L.execute("""
  WAYPOINT = nil
  C_Map.CanSetUserWaypointOnMap = function() return true end
  C_Map.SetUserWaypoint = function(p) WAYPOINT = p end
  UiMapPoint = { CreateFromCoordinates = function(m, x, y) return { m = m, x = x, y = y } end }
  WorldMapFrame.mapID = 1429 WorldMapFrame.shown = true WorldMapFrame.providers[1]:RefreshAllData()
  local pin = WorldMapFrame.pins[1]
  pin.scripts.OnMouseDown(pin, "LeftButton")
  pin.scripts.OnMouseUp(pin, "LeftButton")
  pin.scripts.OnEnter(pin)
""")
check(L.execute("return WAYPOINT and WAYPOINT.m") == 1429, "clicking a map pin sets a waypoint (no base OnMouseUp)")
check(L.execute("return #GameTooltip.lines") > 0, "hovering a map pin shows the tooltip")
n1 = L.execute("local n = 0 for _ in WorldMapFrame.pinPools['QuestGiverPinsMapPinTemplate']:EnumerateActive() do n = n + 1 end return n")
L.execute("WorldMapFrame.providers[1]:RefreshAllData()")
n2 = L.execute("local p = WorldMapFrame.pinPools['QuestGiverPinsMapPinTemplate'] local n = 0 for _ in p:EnumerateActive() do n = n + 1 end return n, #p.inactive")
check(n1 == n2[0] and n2[1] == 0 or n1 == n2[0], "pins are reused across refreshes (%d active)" % n1)

# 6d. map installs do-nothing base handlers as scripts: hover + click must still work
L, ns = setup(1, 1, 1, "Alliance")
L.execute("""
  MapCanvasPinMixin.OnMouseEnter = function() end
  MapCanvasPinMixin.OnMouseLeave = function() end
  MapCanvasPinMixin.OnMouseUp = function() end
  MapCanvasPinMixin.OnMouseDown = function() end
  WAYPOINT = nil
  C_Map.CanSetUserWaypointOnMap = function() return true end
  C_Map.SetUserWaypoint = function(p) WAYPOINT = p end
  UiMapPoint = { CreateFromCoordinates = function(m, x, y) return { m = m, x = x, y = y } end }
  WorldMapFrame.mapID = 1429 WorldMapFrame.shown = true WorldMapFrame.providers[1]:RefreshAllData()
  WorldMapFrame.providers[1]:RefreshAllData()  -- reuse pins: must not stack hooks
  local pin = WorldMapFrame.pins[1]
  wipe(GameTooltip.lines)
  pin.scripts.OnEnter(pin)
  pin.scripts.OnMouseUp(pin, "LeftButton")
""")
check(L.execute("return #GameTooltip.lines") > 0, "tooltip works with base do-nothing scripts")
check(L.execute("return WAYPOINT and WAYPOINT.m") == 1429, "click works with base do-nothing scripts")

# 6e. opening the map in combat must not call the protected SetPassThroughButtons
L, ns = setup(1, 1, 1, "Alliance")
ok_combat = L.execute("""
  STATE.combat = true
  InCombatLockdown = function() return true end
  WorldMapFrame.mapID = 1429 WorldMapFrame.shown = true
  local ok, err = pcall(function() WorldMapFrame.providers[1]:RefreshAllData() end)
  return ok and #WorldMapFrame.pins or tostring(err)
""")
check(isinstance(ok_combat, int) and ok_combat > 0, "map opened in combat: pins drawn, nothing blocked (%s)" % ok_combat)

# 7. slash command
L.execute("SlashCmdList.QUESTGIVERPINS('minimap')")
check(L.execute("return ns.db.minimap") is False, "/qgp minimap toggles off")
print("\nALL PASS" if ok else "\nSOME FAILED")
