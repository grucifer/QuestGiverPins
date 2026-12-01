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
    local icon, trivial = ns.IconFor(giver)
    if not icon then return end
    return map:AcquirePin(TEMPLATE, {
        giver = giver, icon = icon, trivial = trivial, small = small,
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
    local top = api.ArtTopLevel and api.ArtTopLevel()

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
                        Lift(Acquire(map, list[i], zoneID, x, y, px, py, onContinent), top)
                    end
                end
            end
        end
    end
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

-- OpenMap: redraw as the stitched view moves (it sends this a few times a second at most) or switches,
-- and add an on/off switch to OpenMap's own map menu.
local function HookOpenMap()
    local api = _G.OpenMapAPI
    if not api or ns.openMapHooked then return end
    ns.openMapHooked = true
    if api.RegisterCallback then
        api.RegisterCallback(ns, "OpenMap_StitchedChanged", RefreshIfShown)
        api.RegisterCallback(ns, "OpenMap_ViewChanged", function()
            local mapID = WorldMapFrame:IsShown() and WorldMapFrame:GetMapID()
            local info = mapID and C_Map.GetMapInfo(mapID)
            if info and Enum and Enum.UIMapType and info.mapType == Enum.UIMapType.Continent then
                Provider:RefreshAllData()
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
