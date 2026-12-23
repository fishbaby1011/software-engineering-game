"""Developer mode: test switches, story jumps and edits, all off for normal players."""
import os
from collections import namedtuple
from urllib.parse import parse_qs

from domain.items import INVENTORY_CAPACITY, MAX_STACK
from domain.session import integer
from domain.talents import TALENTS
from systems import story

SWITCHES = {
    "invincible": ("受傷立刻回滿", "照樣顯示被打中和扣血數字，再把生命值補滿。"),
    "free_shopping": ("無限金幣", "買東西不扣金幣，也不檢查金幣夠不夠。"),
    "free_talents": ("天賦免點數", "升級天賦不扣點數，也不需要先點滿前置天賦。"),
    "no_encounters": ("不遇小怪", "在冒險區域和皇城走動時，不會進入隨機戰鬥。"),
}
DEFAULT_ON = ("invincible", "free_shopping", "free_talents")
ARRIVED = {"father_talked": True, "opening_seen": True}
PROGRESS = ("relic_obtained", "royal_seal_opened", "sun_seen", "palace_seen", "tablet_read", "king_met")

BossStart = namedtuple("BossStart", "name map_id position flags results")
BOSS_STARTS = {
    "captain": BossStart("隊長", "ruined_city", (2422, 790), {"captain_met": True}, ()),
    "trial_guardian": BossStart("地牢守護者", "trial_dungeon", (1104, 1165), {"captain_met": True}, ("captain",)),
    "king": BossStart("老王", "royal_city", (1140, 600), {flag: True for flag in ("captain_met", *PROGRESS)},
                      ("captain", "trial_guardian")),
}
MAP_STARTS = {
    "fortress_start": "start", "ruined_city": "from_fortress", "trial_dungeon": "entry", "royal_city": "entry",
}
# Label, smallest and largest value the panel will set.
STATS = {"level": ("等級", 1, 99), "attack": ("攻擊", 0, 999), "defense": ("防禦", 0, 99), "max_hp": ("生命上限", 5, 9999)}


def requested(browser):
    """`?dev=1` on the page address, or KR_DEV=1 for the desktop game."""
    if browser is None:
        return os.environ.get("KR_DEV") == "1"
    return parse_qs(str(browser.parent.location.search).lstrip("?")).get("dev") == ["1"]


class DevMode:
    def __init__(self, enabled=False):
        self.enabled = enabled
        self.switches = {name: name in DEFAULT_ON for name in SWITCHES}

    def on(self, name):
        return self.enabled and self.switches[name]

    def toggle(self, name):
        self.switches[name] = not self.switches[name]

    def set_all(self, value):
        self.switches = dict.fromkeys(SWITCHES, value)


def change_stat(player, stat, delta):
    _, low, high = STATS[stat]
    before = getattr(player, stat)
    after = max(low, min(high, before + delta))
    if after == before:
        return
    setattr(player, stat, after)
    if stat == "level":
        # Match natural growth: 40 EXP and 5 HP for each level.
        levels = after - before
        exp = player.exp + 40 * levels
        player.exp = exp if integer(exp) else 0
        player.max_hp = max(5, player.max_hp + 5 * levels)
        player.hp += max(0, 5 * levels)
    player.hp = max(1, min(player.hp, player.max_hp))


def max_talents(session):
    session.skills[:] = [talent.id for talent in TALENTS.values() for _ in range(talent.limit)]


def give_item(session, item, quantity):
    """Add an item up to its stack limit and return how many were added."""
    bag = session.inventory
    if item not in bag and len(bag) >= INVENTORY_CAPACITY:
        return 0
    owned = bag.get(item, 0)
    added = min(quantity, MAX_STACK - owned)
    if added:
        bag[item] = owned + added
    return added


def go_to_map(app, map_id):
    if map_id != "fortress_start":
        app.session.flags.update(ARRIVED)
    if map_id == "ruined_city" and "captain" not in app.session.boss_results:
        story.restart(app.session)
    app.enter_map(map_id, MAP_STARTS[map_id])


def go_to_boss(app, boss):
    """Stand in front of a boss with the story set to just before that fight."""
    start = BOSS_STARTS[boss]
    session = app.session
    session.flags.update(ARRIVED)
    story.restart(session)
    for flag in PROGRESS:
        session.flags.pop(flag, None)
    session.flags.update(start.flags)
    session.boss_results = dict.fromkeys(start.results, "defeated")
    app.enter_map(start.map_id, MAP_STARTS[start.map_id])
    session.position = list(start.position)
