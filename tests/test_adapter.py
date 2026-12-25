"""Lua 5.1 tests at the WoWPro and Connect boundaries."""
from pathlib import Path

import pytest
from lupa.lua51 import LuaRuntime


ROOT = Path(__file__).resolve().parents[1]


def load():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute("""
        NS = {}
        secret = setmetatable({}, {__index=function() touched = true; error("read secret") end})
        function issecretvalue(value) return rawequal(value, secret) end
        setmetatable(_G, {__index=function(_, key)
            if key == "WoWPro" then error("premature host lookup") end
        end})
    """)
    for filename in ("Guide.lua", "Adapter.lua"):
        path = ROOT / filename
        assert path.is_file(), f"Missing {filename}"
        lua.execute('assert(loadstring(...))("NextWoWPro", NS)', path.read_text(encoding="utf-8"))
    lua.execute("setmetatable(_G, nil)")
    return lua


def test_availability_is_lazy_and_needs_the_parser_and_row_selector():
    load().execute("""
        assert(NS.Available() == false)
        WoWPro = {ActiveStepIndex=function() error("probe read a row") end, target={}, action={}}
        assert(NS.Available() == true)
        for _, name in ipairs({"ActiveStepIndex", "target", "action"}) do
            local saved = WoWPro[name]
            for _, value in ipairs({false, 2, secret}) do
                WoWPro[name] = value
                assert(NS.Available() == false)
            end
            WoWPro[name] = saved
        end
        WoWPro = secret
        assert(NS.Available() == false)
    """)


@pytest.fixture
def lua():
    runtime = load()
    runtime.execute("""
        progress = {completion={}, skipped={}}
        WoWProDB = {char={currentguide="Westfall"}}
        WoWProCharDB = {Guide={Westfall=progress}, skippedQIDs={}}
        guide = {GuideLoaded=true, Guides={Westfall={guidetype="Leveling"}},
            Leveling={IsEnabled=function(self) assert(self == guide.Leveling); return true end},
            IsEnabled=function(self) assert(self == guide); return true end,
            rows={{index=1}, {index=2}}, sticky={true},
            action={"K", "C", "T", "A", "R"},
            QID={"1019", "104", "229", "1019"},
            target={"Ignore sticky", "Old Murk-Eye", "Watcher Ladimore", "Courier Hammerfall", "Town"},
        }
        function guide.ActiveStepIndex(...)
            assert(select("#", ...) == 0)
            return guide.rows[2].index
        end
        function guide:QIDsInTable(qid, skips)
            assert(self == guide and skips == WoWProCharDB.skippedQIDs)
            checked = qid
            return skips[tonumber(qid)]
        end
        WoWPro = guide
        local npcs = {
            [104]={"objective", "Old Murk-Eye", "Old Murk-Eye", 391},
            [229]={"turnin", "Watcher Ladimore", "Behüterin Ladimore", 576},
            [1019]={"pickup", "Courier Hammerfall", "Kurier Hammerfall", 10877},
        }
        context = {
            GetQuestTargets=function() error("unexpected quest list lookup") end,
            ResolveQuestNPC=function(qid, name, role)
                lookup = {id=qid, name=name, role=role}
                local npc = npcs[qid]
                if npc and role == npc[1] and name == npc[2] then
                    return english and npc[2] or npc[3], npc[4]
                end
                if qid == nil and name == "Behüterin Ladimore" and role == "turnin" then
                    return name, 576
                end
            end,
        }
    """)
    return runtime


@pytest.mark.parametrize("english", [True, False])
def test_localized_leveling_steps_use_their_quest_role_and_preserve_host_state(lua, english):
    lua.execute("""
        english = ...
        local function check(index, name, id, kind, intent, friendly)
            guide.rows[2].index = index
            local rows = NS.Read(context)
            local target = rows[1]
            assert(#rows == 1 and target.scope == "guide" and target.targetName == name)
            assert(target.npcID == id and target.intent == intent and target.entityKind == kind)
            assert(target.explicitFriendly == friendly and target.priorityHint == nil)
            assert(checked == guide.QID[index] and lookup.id == tonumber(checked))
            assert(lookup.name == guide.target[index])
            local fresh = NS.Read(context)
            assert(fresh ~= rows and fresh[1] ~= target)
        end
        check(2, "Old Murk-Eye", 391, "mob", "kill")
        guide.action[2] = "K"
        check(2, "Old Murk-Eye", 391, "mob", "kill")
        guide.action[2] = "l"
        check(2, "Old Murk-Eye", 391, "mob", "kill")
        check(3, english and "Watcher Ladimore" or "Behüterin Ladimore", 576, "npc", "turnin", true)
        check(4, english and "Courier Hammerfall" or "Kurier Hammerfall", 10877, "npc", "interact", true)
        assert(guide.target[3] == "Watcher Ladimore" and guide.target[4] == "Courier Hammerfall")
    """, english)


def test_missing_or_compound_quest_id_uses_name_lookup_after_skip_check(lua):
    lua.execute("""
        guide.IsEnabled, guide.Leveling = nil, nil
        guide.rows[2].index = 3
        guide.QID[3], guide.target[3] = nil, "  Behüterin Ladimore "
        assert(NS.Read(context)[1].npcID == 576 and checked == nil and lookup.id == nil)
        guide.QID[3] = "229^230"
        assert(NS.Read(context)[1].npcID == 576 and checked == "229^230" and lookup.id == nil)
        guide.QIDsInTable = function(self, qid) return qid == "229^230" end
        lookup = nil
        assert(#NS.Read(context) == 0 and lookup == nil)
    """)


@pytest.mark.parametrize("state", [
    "guide.GuideLoaded = false", "guide.IsEnabled = function() return false end",
    "guide.Leveling.IsEnabled = function() return false end",
    "WoWProDB = nil", "WoWProDB.char.currentguide = ''",
    "guide.Guides.Westfall.guidetype = 'Dailies'", "progress.completion = nil",
    "guide.rows[2].index = nil", "guide.rows[2].index = 5",
    "progress.completion[2] = 'done'", "progress.skipped[2] = true",
    "guide.sticky[2] = true", "WoWProCharDB.skippedQIDs[104] = true",
])
def test_non_targetable_step_is_valid_empty_and_does_not_query_the_database(lua, state):
    lua.execute(state)
    lua.execute("""
        local empty = NS.Read(context)
        assert(#empty == 0 and lookup == nil)
        assert(empty ~= NS.Read(context))
    """)


def test_waits_for_new_parser_tables_after_guide_switch(lua):
    lua.execute("""
        assert(NS.Read(context)[1].npcID == 391)
        guide.Guides.Other = {guidetype="Leveling"}
        WoWProCharDB.Guide.Other = {completion={}}
        WoWProDB.char.currentguide = "Other"
        lookup = nil
        assert(#NS.Read(context) == 0 and #NS.Read(context) == 0 and lookup == nil)
        guide.target = {[2]="Watcher Ladimore"}
        guide.QID[2], guide.action[2] = 229, "T"
        assert(NS.Read(context)[1].npcID == 576 and checked == 229)
    """)


def test_macros_emotes_and_markup_are_rejected_before_lookup(lua):
    lua.execute(r"""
        for _, name in ipairs({"/target Old Murk-Eye", "Old Murk-Eye,wave", "Old Murk-Eye\\n/run evil()",
                "Old Murk-Eye\n/tm 8", "Old Murk-Eye\n", "|cFFFFFFFFOld Murk-Eye|r",
                "[harm] Old Murk-Eye", "Old Murk-Eye;foo", "", true, {}}) do
            guide.target[2] = name
            assert(#NS.Read(context) == 0 and lookup == nil)
        end
    """)


def test_unknown_name_or_missing_questiedb_never_yields_unverified_guide_text(lua):
    lua.execute("""
        guide.target[2] = "No match"
        assert(#NS.Read(context) == 0 and lookup.name == "No match")
        guide.target[2] = "Old Murk-Eye"
        context.ResolveQuestNPC = function() return nil end
        assert(#NS.Read(context) == 0)
    """)


@pytest.mark.parametrize("operation", [
    "guide.IsEnabled", "guide.Leveling.IsEnabled", "guide.ActiveStepIndex",
    "guide.QIDsInTable", "context.ResolveQuestNPC",
])
def test_one_failed_call_drops_previous_target_without_retry_or_error_text(lua, operation):
    lua.execute("""
        NextConnectAPI = {apiMajor=1, RegisterPlugin=function(_, registered) adapter = registered end}
        NS.Register({}, true)
        assert(adapter.OnEnable(context))
        assert(adapter.GetSnapshot(context).candidates[1].npcID == 391)
        calls = 0
        function broken()
            calls = calls + 1
            error("PRIVATE guide data")
        end
    """)
    lua.execute(f"saved = {operation}; {operation} = broken")
    lua.execute("""
        local result = adapter.GetSnapshot(context)
        assert(calls == 1 and result.status == "error" and result.candidates == nil)
        for _, v in pairs(result) do assert(not tostring(v):find("PRIVATE", 1, true)) end
        assert(NS.Available() and calls == 1)
    """)
    lua.execute(f"{operation} = saved")
    lua.execute('assert(adapter.GetSnapshot(context).candidates[1].npcID == 391)')


@pytest.mark.parametrize("damage", [
    "guide.GuideLoaded = secret", "guide.Leveling = secret", "guide.IsEnabled = function() return secret end",
    "WoWProDB.char = secret", "WoWProDB.char.currentguide = secret", "WoWProCharDB.Guide = secret",
    "guide.Guides.Westfall = secret", "guide.Guides.Westfall.guidetype = secret",
    "guide.rows[2].index = secret", "guide.rows[2].index = '2'", "guide.rows[2].index = 1.5",
    "guide.rows[2].index = math.huge", "guide.rows[2].index = 0",
    "guide.sticky = secret", "progress.skipped[2] = secret", "progress.completion = secret",
    "guide.action[2] = secret", "guide.target[2] = secret", "guide.QID[2] = secret",
    "WoWProCharDB.skippedQIDs = secret", "guide.QIDsInTable = function() return secret end",
])
def test_secret_or_invalid_guide_data_never_reaches_resolver(lua, damage):
    lua.execute("assert(NS.Read(context)[1].npcID == 391); lookup = nil")
    lua.execute(damage)
    lua.execute("""
        local ok, value = pcall(NS.Read, context)
        assert((not ok or value == nil) and lookup == nil and not touched)
    """)


@pytest.mark.parametrize("answer", [
    "secret, 391", "'Old Murk-Eye', secret", "'Old Murk-Eye', 0", "'Old Murk-Eye', 1.5",
    "'Old Murk-Eye', '391'", "'/run bad', 391", "'Old Murk-Eye,wave', 391",
])
def test_invalid_resolver_result_is_not_a_candidate(lua, answer):
    lua.execute("assert(NS.Read(context)[1].npcID == 391)")
    lua.execute(f"context.ResolveQuestNPC = function() return {answer} end")
    lua.execute("""
        local ok, value = pcall(NS.Read, context)
        assert((not ok or value == nil) and lookup and not touched)
    """)


def test_secret_leveling_function_is_never_called(lua):
    lua.execute("""
        local calls = 0
        local function restricted() calls = calls + 1; return true end
        issecretvalue = function(value) return rawequal(value, restricted) end
        guide.Leveling.IsEnabled = restricted
        local ok, value = pcall(NS.Read, context)
        assert((not ok or value == nil) and calls == 0 and lookup == nil)
    """)


def test_failed_host_field_access_cannot_break_availability(lua):
    lua.execute("""
        WoWPro = setmetatable({}, {__index=function() error("guide gone") end})
        assert(NS.Available() == false)
    """)
