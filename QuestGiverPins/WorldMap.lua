-- World map pins via a MapCanvas data provider.
-- With OpenMap (seamless stitched map) installed, pins are placed through OpenMapAPI so they line up
-- on the stitched map, show neighbouring zones' givers too, and sit above OpenMap's map art.
local _, ns = ...

local TEMPLATE = "QuestGiverPinsMapPinTemplate"
local abs = math.abs

-- Pins are built in Lua instead of from an XML template: Forever's client has no
-- MapCanvasPinTemplate to inherit from. Like HereBeDragons-Pins (which Questie uses), we hand
-- the map our own pin pool, so the map never looks up a template by name.
local PinMixin = CreateFromMixins(MapCanvasPinMixin or {})
ns.PinMixin = PinMixin

function PinMixin:OnLoad()
    if self.SetScalingLimits then
        self:SetScalingLimits(1, 1.0, 1.2)
    end
end

function PinMixin:OnAcquired(info)
    self.info = info
    ns.EnsurePinScripts(self)
    -- a pin lifted for OpenMap earlier goes back to normal frame-level handling
    if self.qgpLifted and self.SetFixedFrameLevel and not InCombatLockdown() then
        self:SetFixedFrameLevel(false)
        self.qgpLifted = nil
    end
    local size = 16 * (ns.db and ns.db.mapScale or 1) * (info.small and 0.75 or 1)
    self:SetSize(size, size)
    self.Icon:SetTexture(info.icon)
    self.Icon:SetDesaturated(info.trivial and true or false)
    self.Icon:SetAlpha(info.trivial and 0.7 or 1)
    ns.ApplyForeverTint(self, self.Icon, info.forever, info.icon, size, info.trivial and 0.7 or 1, "ARTWORK")
    self:SetPosition(info.x, info.y)
end

function PinMixin:OnMouseEnter()
    if self.info then ns.ShowTooltip(self, self.info.giver, true) end
end

function PinMixin:OnMouseLeave()
    GameTooltip:Hide()
end

-- Use the game's mouse handlers when it has them (map panning etc.), then handle our click.
local baseMouseDown = MapCanvasPinMixin and MapCanvasPinMixin.OnMouseDown
local baseMouseUp = MapCanvasPinMixin and MapCanvasPinMixin.OnMouseUp

function PinMixin:OnMouseDown(button, ...)
    if baseMouseDown then baseMouseDown(self, button, ...) end
end

function PinMixin:OnMouseUp(button, ...)
    if baseMouseUp then baseMouseUp(self, button, ...) end
    -- setting the same waypoint twice is harmless if the base handler already did it
    if self:IsMouseOver() then
        self:OnMouseClickAction(button)
    end
end

function PinMixin:OnMouseClickAction(button)
    if button == "LeftButton" and self.info then
        ns.SetWaypoint(self.info.wpMap, self.info.wpX, self.info.wpY)
    end
end

local function OnEnterScript(self) self:OnMouseEnter() end
local function OnLeaveScript(self) self:OnMouseLeave() end
local function OnMouseDownScript(self, button) self:OnMouseDown(button) end
local function OnMouseUpScript(self, button) self:OnMouseUp(button) end

-- The map's AcquirePin asserts that a NEW pin has no OnEnter/OnLeave script, then installs its
-- own mouse scripts. So pins are created without scripts, and once the map is done (OnAcquired
-- runs last) each script is checked once per pin: empty -> ours; already our method -> keep;
-- anything else (e.g. a do-nothing base handler) -> ours hooked on after it.
local SCRIPTS = {
    { "OnEnter", "OnMouseEnter", OnEnterScript },
    { "OnLeave", "OnMouseLeave", OnLeaveScript },
    { "OnMouseDown", "OnMouseDown", OnMouseDownScript },
    { "OnMouseUp", "OnMouseUp", OnMouseUpScript },
}
local function EnsureScripts(pin)
    if pin.qgpScriptsChecked then return end
    pin.qgpScriptsChecked = true
    for _, s in ipairs(SCRIPTS) do
        local script, method, ours = s[1], s[2], s[3]
        local current = pin:GetScript(script)
        if not current then
            pin:SetScript(script, ours)
        elseif current ~= pin[method] and current ~= ours then
            pin:HookScript(script, ours)
        end
    end
end
ns.EnsurePinScripts = EnsureScripts

local function CreatePin(map)
    local pin = CreateFrame("Frame", nil, map:GetCanvas())
    Mixin(pin, PinMixin)
    pin:SetSize(16, 16)
    pin.Icon = pin:CreateTexture(nil, "ARTWORK")
    pin.Icon:SetAllPoints()
    pin:EnableMouse(true) -- no scripts here: see EnsureScripts
    -- The map's CheckMouseButtonPassthrough calls SetPassThroughButtons, a protected function that
    -- is blocked during combat (ADDON_ACTION_BLOCKED) when our refresh started the call. Our pins
    -- don't need pass-through buttons, so this pin gets a harmless stand-in.
    pin.SetPassThroughButtons = function() end
    pin:OnLoad()
    return pin
end

-- A minimal frame pool with the methods MapCanvas calls on map.pinPools[template].
local function NewPinPool(map)
    local pool = { active = {}, inactive = {} }
    function pool:Acquire()
        local pin = table.remove(self.inactive)
        local isNew = false
        if not pin then
            pin = CreatePin(map)
            isNew = true
        end
        self.active[pin] = true
        pin:Show()
        return pin, isNew
    end
    function pool:Release(pin)
        if not self.active[pin] then return false end
        self.active[pin] = nil
        pin:Hide()
        pin:ClearAllPoints()
        pin.info = nil
        if pin.OnReleased then pin:OnReleased() end
        self.inactive[#self.inactive + 1] = pin
        return true
    end
    function pool:ReleaseAll()
        local list = {}
        for pin in pairs(self.active) do list[#list + 1] = pin end
        for _, pin in ipairs(list) do self:Release(pin) end
    end
    function pool:EnumerateActive() return pairs(self.active) end
    function pool:GetNextActive(current) return (next(self.active, current)) end
    function pool:IsActive(pin) return self.active[pin] ~= nil end
    function pool:GetNumActive()
        local n = 0
        for _ in pairs(self.active) do n = n + 1 end
        return n
    end
    return pool
end

local function EnsurePinPool(map)
    if map.pinPools and not map.pinPools[TEMPLATE] then
        map.pinPools[TEMPLATE] = NewPinPool(map)
    end
end

local Provider = CreateFromMixins(MapCanvasDataProviderMixin)

function Provider:RemoveAllData()
    local map = self:GetMap()
    EnsurePinPool(map)
    map:RemoveAllPinsByTemplate(TEMPLATE)
end

local function Acquire(map, giver, zoneID, x, y, px, py, small)
    local icon, trivial, forever = ns.IconFor(giver)
    if not icon then return end
    return map:AcquirePin(TEMPLATE, {
        giver = giver, icon = icon, trivial = trivial, forever = forever, small = small,
        x = px, y = py, wpMap = zoneID, wpX = x, wpY = y,
    })
end

local function AddZonePins(map, zoneID, rect)
    local list = ns.pins[zoneID]
    if not list then return end
    for i = 1, #list, 3 do
        local x, y = list[i + 1], list[i + 2]
        local px, py = x, y
        if rect then
            px = rect.minX + x * (rect.maxX - rect.minX)
            py = rect.minY + y * (rect.maxY - rect.minY)
        end
        Acquire(map, list[i], zoneID, x, y, px, py, rect ~= nil)
    end
end

---------------------------------------------------------------------------
-- OpenMap support
---------------------------------------------------------------------------
local NEAR = 0.5       -- on a zone: pins this far (in map widths) beyond the zone underneath
local VIEW_NEAR = 1.5  -- on a continent: pins within this many half-views of the view's centre

local function OpenMapStitched()
    local api = _G.OpenMapAPI
    return api and api.IsStitched and api.IsStitched() and api or nil
end

local ICONS_ABOVE = 5  -- OpenMap's own icons (townsfolk, flight masters ...) use up to this many levels over its icon layer

-- The level our pins go above: OpenMap's art top, and (OpenMap v0.8.19+) its own icon layer, as Questie's
-- quest icons do. nil while OpenMap hasn't built its art yet.
local function LiftTop(api)
    local top = api.ArtTopLevel and api.ArtTopLevel()
    local fl = WorldMapFrame.GetPinFrameLevelsManager and WorldMapFrame:GetPinFrameLevelsManager()
    if fl and fl.GetValidFrameLevel then
        local ok, icons = pcall(fl.GetValidFrameLevel, fl, "PIN_FRAME_LEVEL_OPENMAP_ICONS")
        if ok and type(icons) == "number" and icons > 0 then
            top = math.max(top or 0, icons + ICONS_ABOVE)
        end
    end
    return top
end

local function Lift(pin, top)
    if not (pin and top) or InCombatLockdown() then return end
    if pin:GetFrameLevel() > top then return end
    if pin.SetFixedFrameLevel then pin:SetFixedFrameLevel(false) end
    pin:SetFrameLevel(top + 2)
    if pin.SetFixedFrameLevel then pin:SetFixedFrameLevel(true) end
    pin.qgpLifted = true
end

local function AddStitchedPins(map, api, hostID)
    local info = C_Map.GetMapInfo(hostID)
    local mapType = info and info.mapType
    local UIMapType = Enum and Enum.UIMapType
    if UIMapType and (mapType == UIMapType.World or mapType == UIMapType.Cosmic) then return end
    local onContinent = UIMapType and mapType == UIMapType.Continent

    local cu, cv, half
    if onContinent then
        local u, v, zoom = api.GetView()
        if not u then return end
        cu, cv, half = u, v, VIEW_NEAR * 0.5 / math.max(zoom or 1, 1)
    end
    local top = LiftTop(api)
    local placed = 0

    for zoneID, list in pairs(ns.pins) do
        for i = 1, #list, 3 do
            local x, y = list[i + 1], list[i + 2]
            local u, v = api.WorldFromMap(zoneID, x, y)
            if u then
                local keep = true
                if onContinent then keep = abs(u - cu) <= half and abs(v - cv) <= half end
                if keep then
                    local px, py = api.MapFromWorld(hostID, u, v)
                    if px and (onContinent or (px >= -NEAR and px <= 1 + NEAR and py >= -NEAR and py <= 1 + NEAR)) then
                        local pin = Acquire(map, list[i], zoneID, x, y, px, py, onContinent)
                        if pin then
                            placed = placed + 1
                            Lift(pin, top)
                        end
                    end
                end
            end
        end
    end
    ns.lastDraw = { stitched = true, host = hostID, continent = onContinent and true or false, placed = placed, top = top }
    -- OpenMap builds its art in the background after login: until then there's no level to lift to
    if not top and placed > 0 then ns.RefreshSoon(1) end
end

-- Lift our shown pins again (if anything put them back under OpenMap's art or icons)
local function ReLift()
    local api = OpenMapStitched()
    local pool = WorldMapFrame.pinPools and WorldMapFrame.pinPools[TEMPLATE]
    if not (api and pool and WorldMapFrame:IsShown()) then return end
    local top = LiftTop(api)
    if not top then return end
    for pin in pool:EnumerateActive() do Lift(pin, top) end
end

---------------------------------------------------------------------------

function Provider:RefreshAllData()
    self:RemoveAllData()
    if not (ns.ready and ns.db.worldMap) then return end
    local map = self:GetMap()
    local mapID = map:GetMapID()
    if not mapID then return end

    local api = OpenMapStitched()
    if api then
        AddStitchedPins(map, api, mapID)
        return
    end
    ns.lastDraw = { stitched = false, host = mapID, placed = ns.pins[mapID] and #ns.pins[mapID] / 3 or 0 }

    if ns.pins[mapID] then
        AddZonePins(map, mapID, nil)
        return
    end

    if ns.db.continent then
        local info = C_Map.GetMapInfo(mapID)
        if info and Enum and Enum.UIMapType and info.mapType == Enum.UIMapType.Continent then
            for zoneID in pairs(ns.pins) do
                local minX, maxX, minY, maxY = C_Map.GetMapRectOnMap(zoneID, mapID)
                if minX and maxX > minX then
                    AddZonePins(map, zoneID, { minX = minX, maxX = maxX, minY = minY, maxY = maxY })
                end
            end
        end
    end
end

function Provider:OnMapChanged()
    self:RefreshAllData()
end

EnsurePinPool(WorldMapFrame)
WorldMapFrame:AddDataProvider(Provider)

local function RefreshIfShown()
    if WorldMapFrame:IsShown() then
        Provider:RefreshAllData()
    end
end
table.insert(ns.listeners, RefreshIfShown)

-- one refresh a little later (however many ask meanwhile): lets OpenMap finish switching to its map first
local refreshQueued = false
function ns.RefreshSoon(delay)
    if refreshQueued then return end
    refreshQueued = true
    C_Timer.After(delay or 0, function()
        refreshQueued = false
        RefreshIfShown()
    end)
end
-- the map just opened: draw again on the next frame, after OpenMap has set itself up for this opening
WorldMapFrame:HookScript("OnShow", function() if _G.OpenMapAPI then ns.RefreshSoon(0) end end)

-- OpenMap: redraw as the stitched view moves (it sends this a few times a second at most) or switches,
-- and add an on/off switch to OpenMap's own map menu.
local function HookOpenMap()
    local api = _G.OpenMapAPI
    if not api or ns.openMapHooked then return end
    ns.openMapHooked = true
    if api.RegisterCallback then
        api.RegisterCallback(ns, "OpenMap_StitchedChanged", function() ns.RefreshSoon(0) end)
        -- (OpenMapAPI v6+) which of OpenMap's maps is on screen changed: draw for it
        api.RegisterCallback(ns, "OpenMap_Showing", function() ns.RefreshSoon(0) end)
        api.RegisterCallback(ns, "OpenMap_ViewChanged", function()
            local mapID = WorldMapFrame:IsShown() and WorldMapFrame:GetMapID()
            local info = mapID and C_Map.GetMapInfo(mapID)
            if info and Enum and Enum.UIMapType and info.mapType == Enum.UIMapType.Continent then
                Provider:RefreshAllData()
            else
                ReLift()
            end
        end)
    end
    if api.RegisterMenuToggle then
        api.RegisterMenuToggle("QuestGiverPins", {
            id = "pins",
            label = "Quest giver pins",
            icon = ns.ICON_AVAILABLE,
            section = "Quest Giver Pins",
            get = function() return ns.db and ns.db.worldMap end,
            set = function(on)
                if not ns.db then return end
                ns.db.worldMap = on and true or false
                ns.NotifyChanged()
            end,
        })
    end
end
HookOpenMap()

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:RegisterEvent("PLAYER_REGEN_ENABLED") -- pins can't be lifted above OpenMap's art in combat: redo after
ev:SetScript("OnEvent", function(_, event)
    if event == "PLAYER_LOGIN" then HookOpenMap() end
    if OpenMapStitched() then RefreshIfShown() end
end)

-- /qgp debug: what the world map side sees right now
function ns.MapDebug()
    local p = function(...) print("|cffffd100QGP debug:|r " .. string.format(...)) end
    local api = _G.OpenMapAPI
    p("world map pins setting: %s; map open: %s; map id: %s", tostring(ns.db and ns.db.worldMap),
        tostring(WorldMapFrame:IsShown()), tostring(WorldMapFrame:GetMapID()))
    if api then
        p("OpenMap API v%s.%s; stitched: %s; showing: %s; art top: %s; lift to: %s",
            tostring(api.major), tostring(api.version), tostring(api.IsStitched and api.IsStitched()),
            tostring(api.Showing and api.Showing()), tostring(api.ArtTopLevel and api.ArtTopLevel()),
            tostring(LiftTop(api)))
    else
        p("OpenMap: not loaded")
    end
    local d = ns.lastDraw
    if d then
        p("last draw: %s map %s%s, %d pins placed, lifted to %s", d.stitched and "stitched" or "Blizzard",
            tostring(d.host), d.continent and " (continent)" or "", d.placed or 0, tostring(d.top))
    else
        p("last draw: none yet (open the map)")
    end
    local pool = WorldMapFrame.pinPools and WorldMapFrame.pinPools[TEMPLATE]
    if pool then
        local n, shown, low, minL, maxL = 0, 0, 0, nil, nil
        local top = api and LiftTop(api)
        for pin in pool:EnumerateActive() do
            n = n + 1
            if pin:IsShown() and (pin:GetAlpha() or 1) > 0 then shown = shown + 1 end
            local l = pin:GetFrameLevel()
            minL, maxL = math.min(minL or l, l), math.max(maxL or l, l)
            if top and l <= top then low = low + 1 end
        end
        p("pins on the map: %d (%d visible), frame levels %s-%s, %d under OpenMap's layers", n, shown,
            tostring(minL), tostring(maxL), low)
    else
        p("no pin pool on the world map")
    end
end
