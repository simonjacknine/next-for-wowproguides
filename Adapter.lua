local _, NS = ...

local function is(value, kind)
    return NS.Readable(value) and type(value) == kind
end

local function host()
    local addon = _G.WoWPro
    if is(addon, "table") and is(addon.ActiveStepIndex, "function")
        and is(addon.target, "table") and is(addon.action, "table") then
        return addon
    end
end

function NS.Available()
    local ok, addon = pcall(host)
    return ok and addon ~= nil
end

-- Guide.lua protects the whole read. Never treat a secret flag as an
-- unskipped row, or an unreadable QID as permission for a name-only lookup.
local function checked(value)
    if not NS.Readable(value) then error("Unreadable guide value") end
    return value
end

local function at(t, key)
    if checked(t) == nil then return nil end
    if type(t) ~= "table" then error("Invalid guide table") end
    return checked(t[key])
end

local function plainName(raw)
    -- WoW-Pro's target tag also accepts commands and "name,emote". Check
    -- before SafeName removes colour escapes and surrounding whitespace.
    if not is(raw, "string") or raw:find("[%c,|\\]") then return end
    return NS.SafeName(raw)
end

local roles = {A="pickup", T="turnin", K="objective", C="objective", l="objective"}
local lastTargets, lastGuide

local function activeStep(addon)
    if checked(addon.GuideLoaded) ~= true then return end
    local enabled = checked(addon.IsEnabled)
    if enabled and not checked(enabled(addon)) then return end
    local leveling = checked(addon.Leveling)
    if leveling then
        local moduleEnabled = at(leveling, "IsEnabled")
        if not checked(moduleEnabled(leveling)) then return end
    end

    local id = at(at(_G.WoWProDB, "char"), "currentguide")
    if type(id) ~= "string" or id == "" then return end
    if at(at(addon.Guides, id), "guidetype") ~= "Leveling" then return end
    local character = _G.WoWProCharDB
    local state = at(at(character, "Guide"), id)
    local completion = at(state, "completion")
    if type(completion) ~= "table" then return end

    -- The saved ID can advance before WoWPro_Parser replaces the tag tables.
    if addon.target == lastTargets and id ~= lastGuide then return end
    lastTargets, lastGuide = addon.target, id
    local index = checked(addon.ActiveStepIndex())
    if index == nil then return end
    if not NS.Integer(index) then error("Invalid active step index") end
    if at(addon.sticky, index) or at(completion, index) or at(state.skipped, index) then return end

    local role = roles[at(addon.action, index)]
    if not role then return end
    local name = plainName(at(addon.target, index))
    if not name then return end
    local rawID = at(addon.QID, index)
    if rawID ~= nil then
        if type(rawID) ~= "number" and type(rawID) ~= "string" then error("Invalid quest ID") end
        local skipped = checked(character.skippedQIDs)
        local inTable = checked(addon.QIDsInTable)
        if skipped and inTable and checked(inTable(addon, rawID, skipped)) then return end
    end

    -- WoW-Pro interprets compound tags for skips. Only a single positive
    -- quest ID can narrow the localized NPC search.
    local questID = tonumber(rawID)
    return name, role, NS.Integer(questID) and questID or nil
end

function NS.Read(context)
    local addon = host()
    if not addon then return nil end
    local name, role, questID = activeStep(addon)
    if not name then return {} end

    local localized, npcID = context.ResolveQuestNPC(questID, name, role)
    if checked(localized) == nil then return {} end
    local target = plainName(localized)
    if not target or not NS.Integer(npcID) then return nil end
    local friendly = role ~= "objective"
    return {{targetName=target, npcID=npcID, scope="guide",
        entityKind=friendly and "npc" or "mob",
        intent=role == "turnin" and "turnin" or friendly and "interact" or "kill",
        explicitFriendly=friendly or nil}}
end
