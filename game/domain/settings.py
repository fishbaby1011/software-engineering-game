from dataclasses import dataclass, field
import copy
from domain.session import DEFAULT_PLAYER_NAME, normalize_player_name

VOLUMES = {"master": 70, "music": 60, "effects": 80, "ambient": 50}
KEYS = {
    "up": "w", "down": "s", "left": "a", "right": "d",
    "confirm": "return", "cancel": "escape", "sprint": "left shift",
    "attack": "j", "skill": "k", "menu": "tab",
}
FALLBACKS = {
    "up": ("up",), "down": ("down",), "left": ("left",), "right": ("right",),
    "confirm": ("return", "z"), "cancel": ("escape", "x"),
}
ALLOWED_KEYS = set("abcdefghijklmnopqrstuvwxyz0123456789") | {
    "space", "return", "escape", "tab", "left shift", "right shift",
    "left ctrl", "right ctrl", "up", "down", "left", "right",
}


@dataclass
class Settings:
    volumes: dict = field(default_factory=lambda: dict(VOLUMES))
    keys: dict = field(default_factory=lambda: dict(KEYS))
    default_player_name: str = DEFAULT_PLAYER_NAME

    def copy(self):
        return copy.deepcopy(self)

    def rebind(self, action, key):
        if action not in KEYS or key not in ALLOWED_KEYS:
            raise ValueError("請使用英文字母、數字或一般操作鍵。")
        for other, bindings in FALLBACKS.items():
            if other != action and key in bindings:
                raise ValueError("這個按鍵是固定的移動／確認／返回鍵。")
        if any(other != action and value == key for other, value in self.keys.items()):
            raise ValueError("這個按鍵已被其他動作使用。")
        self.keys[action] = key

    def to_dict(self):
        return {"schemaVersion": 1, "volumes": dict(self.volumes), "keys": dict(self.keys),
                "defaultPlayerName": self.default_player_name}

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or type(data.get("schemaVersion")) is not int or data["schemaVersion"] != 1:
            raise ValueError("設定版本不支援。")
        volumes, keys = data.get("volumes"), data.get("keys")
        if not isinstance(volumes, dict) or set(volumes) != set(VOLUMES):
            raise ValueError("音量設定不完整。")
        if any(type(value) is not int or not 0 <= value <= 100 for value in volumes.values()):
            raise ValueError("音量設定超出範圍。")
        if not isinstance(keys, dict) or set(keys) != set(KEYS) or any(
            not isinstance(value, str) or value not in ALLOWED_KEYS for value in keys.values()
        ) or len(set(keys.values())) != len(keys):
            raise ValueError("鍵位設定無效或重複。")
        for action, key in keys.items():
            if any(other != action and key in fixed for other, fixed in FALLBACKS.items()):
                raise ValueError("鍵位設定與固定按鍵衝突。")
        name = data.get("defaultPlayerName", DEFAULT_PLAYER_NAME)
        if not isinstance(name, str):
            raise ValueError("玩家名稱無效。")
        return cls(dict(volumes), dict(keys), normalize_player_name(name))
