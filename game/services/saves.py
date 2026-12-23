import json
from datetime import datetime, timezone, timedelta
from domain.session import GameSession
from domain.settings import Settings
from adapters.storage import StorageError


class SaveService:
    def __init__(self, storage, prefix="kr.save"):
        self.storage = storage
        self.prefix = prefix

    def key(self, slot):
        if type(slot) is not int or not 1 <= slot <= 3:
            raise ValueError("請選擇第 1 至第 3 個存檔欄位。")
        return f"{self.prefix}.{slot}"

    def save(self, slot, session):
        payload = session.to_dict()
        GameSession.from_dict(payload)
        payload.update(schemaVersion=1, savedAt=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"))
        # ASCII JSON also avoids Unicode loss across pygbag's JS string bridge.
        self.storage.write(self.key(slot), json.dumps(payload, ensure_ascii=True, allow_nan=False))

    def load(self, slot):
        text = self.storage.read(self.key(slot))
        if text is None:
            raise ValueError("這個欄位尚無存檔。")
        try:
            data = json.loads(text)
            if not isinstance(data, dict) or type(data.get("schemaVersion")) is not int or data["schemaVersion"] != 1:
                raise ValueError("存檔版本不支援。")
            if not isinstance(data.get("savedAt"), str):
                raise ValueError("存檔時間無效。")
            datetime.fromisoformat(data["savedAt"])
            return GameSession.from_dict(data), data["savedAt"]
        except (json.JSONDecodeError, TypeError, OverflowError) as error:
            raise ValueError("存檔損壞，請選擇其他欄位。") from error

    def list_slots(self):
        result = []
        for slot in range(1, 4):
            try:
                if self.storage.read(self.key(slot)) is None:
                    result.append({"slot": slot, "state": "empty"})
                    continue
                session, saved_at = self.load(slot)
                result.append({"slot": slot, "state": "valid", "session": session, "savedAt": saved_at})
            except (ValueError, StorageError) as error:
                result.append({"slot": slot, "state": "error", "message": str(error)})
        return result


class SettingsService:
    def __init__(self, storage):
        self.storage = storage

    def load(self):
        try:
            raw = self.storage.read("kr.settings")
            return (Settings() if raw is None else Settings.from_dict(json.loads(raw))), None
        except (ValueError, TypeError, StorageError):
            return Settings(), "設定無法讀取，已使用預設值；原資料未被覆寫。"

    def save(self, settings):
        data = settings.to_dict()
        Settings.from_dict(data)
        self.storage.write("kr.settings", json.dumps(data, ensure_ascii=True))
