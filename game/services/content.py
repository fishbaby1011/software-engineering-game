import json
from pathlib import Path
from domain.session import identifier
from domain.shop import Offer


class ContentRepository:
    def __init__(self, root):
        self.root = Path(root)
        self.dialogues = self._read("dialogues.json")

    def _read(self, filename):
        return json.loads((self.root / filename).read_text(encoding="utf-8"))

    def load_map(self, map_id):
        if not identifier(map_id):
            raise ValueError("地圖名稱無效。")
        try:
            data = self._read(f"maps/{map_id}.json")
        except (OSError, ValueError) as error:
            raise ValueError("存檔使用的地圖不存在或無法讀取。") from error
        if data.get("type") != "map" or data.get("orientation") != "orthogonal":
            raise ValueError("目前僅支援正交 Tiled 地圖。")
        return data

    def dialogue(self, dialogue_id):
        return self.dialogues[dialogue_id]

    def shop(self, shop_id):
        try:
            data = self._read("shops.json")[shop_id]
            name = data["name"]
            goods = tuple(Offer(**offer) for offer in data["goods"])
            if not isinstance(name, str) or not name.strip() or not goods:
                raise ValueError("缺少商店名稱或商品。")
            if len({offer.item for offer in goods}) != len(goods):
                raise ValueError("商店包含重複商品。")
            return name, goods
        except (OSError, TypeError, KeyError, ValueError) as error:
            raise ValueError("商店的商品清單無法讀取。") from error
