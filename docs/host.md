# WoW-Pro Leveling targets

Enable **WoW-Pro Leveling** and install **QuestieDB**. `NextWoWPro` supplies one source, `guide:wowpro`, for both `WoWPro` and `WoWPro_Leveling`.

**Client preview** · WoW Forever, Classic Era, TBC Anniversary, Mists Classic. The [manifest](../tools/product.json) pins the tested interface numbers. Verify the host in game before release.

[WoW-Pro Leveling](https://github.com/Ludovicus-Maior/WoW-Pro-Guides/blob/2026.12.10.A/WoWPro_Leveling/WoWPro_Leveling.toc) also ships for Retail. The plugin needs QuestieDB to match and localize NPCs. Core disables this provider on Retail.

## Host version checked

Reviewed [WoW-Pro v2026.12.10.A](https://www.curseforge.com/wow/addons/wow-pro/files/10200426) against the [2026.12.10.A source tag](https://github.com/Ludovicus-Maior/WoW-Pro-Guides/tree/2026.12.10.A). These step tables are version-dependent. Recheck the following behavior when updating the host.

| Host source | Read contract |
| --- | --- |
| [Events](https://github.com/Ludovicus-Maior/WoW-Pro-Guides/blob/2026.12.10.A/WoWPro/WoWPro_Events.lua#L13-L16) | `WoWPro.ActiveStepIndex()` selects the first row after the active sticky rows. A missing index means no active step. |
| [Parser](https://github.com/Ludovicus-Maior/WoW-Pro-Guides/blob/2026.12.10.A/WoWPro/WoWPro_Parser.lua#L1327) | Parsing replaces the tag tables. If `WoWProDB.char.currentguide` changes while the previous `target` table remains, the adapter waits for new rows. |
| [Row update](https://github.com/Ludovicus-Maior/WoW-Pro-Guides/blob/2026.12.10.A/WoWPro/WoWPro_RowUpdate.lua#L1406-L1564) and [broker](https://github.com/Ludovicus-Maior/WoW-Pro-Guides/blob/2026.12.10.A/WoWPro/WoWPro_Broker.lua#L265-L275) | Check the loaded Leveling guide, module enablement, sticky flag and `WoWProCharDB.Guide` completion and skip state. Pass the original QID tag to `WoWPro:QIDsInTable` for character-wide skips. |

The adapter reads the current step on each snapshot. It leaves the host's data, controls and bindings untouched.

## Name resolution

| Action | Role for `context.ResolveQuestNPC(questID, name, role)` | Candidate |
| --- | --- | --- |
| `A` | `pickup` | NPC, interact |
| `T` | `turnin` | NPC, turn in |
| `K`, `C`, lowercase `l` | `objective` | Mob, kill |

Only a plain target name reaches the resolver. Macro commands, escaped newlines, color markup and comma-separated emotes are rejected before cleanup. A single positive quest ID narrows the lookup. Missing or compound QIDs use the name lookup with a nil quest ID. Core uses QuestieDB to match the guide's name and supply the game client's localized name and NPC ID. The adapter receives no database objects.

A successful lookup yields one candidate with no priority hint. Pickups and turn-ins set `explicitFriendly=true` to preserve their role on native name collisions. Travel, skipped or completed steps, unknown names and a missing database produce a valid empty result. A failed call, secret step data or malformed index discards the snapshot. The next read can recover without retaining the prior target or host error text.

## Verification

Run `python -m pytest -q tests/test_adapter.py` with Lupa's Lua 5.1 runtime. A separate read-only check used the released active-row, sticky-count and skip functions and [Forever Alliance](https://github.com/Ludovicus-Maior/WoW-Pro-Guides/tree/2026.12.10.A/WoWPro_Leveling/Forever/Alliance) target tags for Old Murk-Eye (quest 104), Watcher Ladimore (229) and Courier Hammerfall (1019). It used simulated rows and English and German resolver responses.

In the Forever client, check those steps with QuestieDB, including Behüterin Ladimore and Kurier Hammerfall on a German client. Skip a quest, switch guides, disable Leveling and change steps in combat. Verify the first master action after combat and ordinary quest fallback. The offline checks do not establish live localization, timing or taint safety.
