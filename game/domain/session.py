from dataclasses import dataclass, field, asdict
import math
import re
from domain.items import EQUIPMENT_SLOTS, INVENTORY_CAPACITY, MAX_STACK, POTION

RELIC_BONUS = 25
STARTING_HP = 20
DEFAULT_PLAYER_NAME = "旅人"
PLAYER_NAME_LIMIT = 24
ENCOUNTER_COOLDOWN = 8.0
ENCOUNTER_STEP_LENGTH = 32.0
MAX_GOLD = 1_000_000


def normalize_player_name(value):
    name = value.strip()
    if not name:
        raise ValueError("請輸入玩家名稱。")
    if len(name) > PLAYER_NAME_LIMIT:
        raise ValueError(f"玩家名稱最多 {PLAYER_NAME_LIMIT} 個字元。")
    if not name.isprintable():
        raise ValueError("名稱只能包含可顯示的字元。")
    return name


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9_]{1,64}", value) is not None


def integer(value, low=0, high=1_000_000):
    return type(value) is int and low <= value <= high


@dataclass
class Player:
    name: str = DEFAULT_PLAYER_NAME
    level: int = 1
    exp: int = 0
    hp: int = STARTING_HP
    max_hp: int = STARTING_HP
    attack: int = 7
    defense: int = 2
    gold: int = 0
    skill_points: int = 0


@dataclass
class GameSession:
    player: Player = field(default_factory=Player)
    map_id: str = "fortress_start"
    position: list = field(default_factory=lambda: [720.0, 480.0])
    inventory: dict = field(default_factory=lambda: {POTION: 3})
    equipment: dict = field(default_factory=lambda: dict.fromkeys(EQUIPMENT_SLOTS))
    skills: list = field(default_factory=list)
    flags: dict = field(default_factory=dict)
    boss_results: dict = field(default_factory=dict)
    play_time: float = 0.0
    encounter_cooldown: float = 0.0
    encounter_step_progress: float = 0.0
    map_layout_version: int = 0

    def to_dict(self):
        return {
            "player": asdict(self.player),
            "world": {"mapId": self.map_id, "position": list(self.position),
                      "layoutVersion": self.map_layout_version},
            "inventory": dict(self.inventory), "equipment": dict(self.equipment),
            "skills": list(self.skills), "flags": dict(self.flags),
            "bossResults": dict(self.boss_results), "playTimeSeconds": int(self.play_time),
            "encounters": {
                "cooldownSeconds": self.encounter_cooldown,
                "stepProgress": self.encounter_step_progress,
            },
        }

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValueError("存檔內容不是物件。")
        p = data.get("player")
        if not isinstance(p, dict) or set(p) != set(Player.__dataclass_fields__):
            raise ValueError("角色資料不完整。")
        if not isinstance(p["name"], str) or not 1 <= len(p["name"]) <= PLAYER_NAME_LIMIT:
            raise ValueError("角色名稱無效。")
        for key, value in p.items():
            if key != "name" and not integer(value, 1 if key in ("level", "max_hp") else 0):
                raise ValueError("角色數值無效。")
        if p["hp"] > p["max_hp"]:
            raise ValueError("生命值超過上限。")
        world = data.get("world", {})
        if not isinstance(world, dict) or not identifier(world.get("mapId")):
            raise ValueError("地圖資料無效。")
        pos = world.get("position")
        layout_version = world.get("layoutVersion", 0)
        if not integer(layout_version):
            raise ValueError("地圖版本無效。")
        if not isinstance(pos, list) or len(pos) != 2 or any(
            type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 100_000 for v in pos
        ):
            raise ValueError("角色座標無效。")
        inventory = data.get("inventory")
        if not isinstance(inventory, dict) or len(inventory) > INVENTORY_CAPACITY or any(
            not identifier(k) or not integer(v, 1, MAX_STACK) for k, v in inventory.items()
        ):
            raise ValueError("背包資料無效。")
        equipment = data.get("equipment")
        if not isinstance(equipment, dict) or not {"weapon", "hat"} <= equipment.keys() <= EQUIPMENT_SLOTS.keys() or any(
            v is not None and not identifier(v) for v in equipment.values()
        ):
            raise ValueError("裝備資料無效。")
        skills = data.get("skills")
        if not isinstance(skills, list) or len(skills) > 100 or any(not identifier(v) for v in skills):
            raise ValueError("技能資料無效。")
        flags, bosses = data.get("flags"), data.get("bossResults")
        if not isinstance(flags, dict) or any(not identifier(k) or type(v) is not bool for k, v in flags.items()):
            raise ValueError("劇情旗標無效。")
        if not isinstance(bosses, dict) or any(
            not identifier(k) or v not in ("defeated", "spared") for k, v in bosses.items()
        ):
            raise ValueError("Boss 資料無效。")
        elapsed = data.get("playTimeSeconds")
        if not integer(elapsed, 0, 100_000_000):
            raise ValueError("遊玩時間無效。")
        encounters = data.get("encounters", {})
        if not isinstance(encounters, dict):
            raise ValueError("小怪遭遇資料無效。")
        cooldown = encounters.get("cooldownSeconds", 0.0)
        progress = encounters.get("stepProgress", 0.0)
        if (type(cooldown) not in (int, float) or not 0 <= cooldown <= ENCOUNTER_COOLDOWN
                or type(progress) not in (int, float) or not 0 <= progress < ENCOUNTER_STEP_LENGTH):
            raise ValueError("小怪遭遇進度無效。")
        return cls(Player(**p), world["mapId"], list(pos), dict(inventory), {**dict.fromkeys(EQUIPMENT_SLOTS), **equipment},
                   list(skills), dict(flags), dict(bosses), float(elapsed), cooldown, progress, layout_version)
