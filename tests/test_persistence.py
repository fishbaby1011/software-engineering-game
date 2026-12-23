import json
import pytest
from adapters.storage import FileStorage, StorageError
from domain.session import GameSession
from domain.settings import Settings
from services.saves import SaveService, SettingsService


def test_three_slots_are_independent_and_settings_survive_loading(tmp_path):
    storage = FileStorage(tmp_path)
    saves = SaveService(storage)
    session = GameSession()
    for slot in range(1, 4):
        session.player.gold = slot * 10
        session.position = [720 + slot, 480]
        saves.save(slot, session)
    settings = Settings()
    settings.volumes["master"] = 35
    SettingsService(storage).save(settings)
    for slot in range(1, 4):
        loaded, _ = saves.load(slot)
        assert loaded.player.name == "旅人"
        assert storage.read(f"kr.save.{slot}").isascii()
        assert loaded.player.gold == slot * 10
        assert loaded.position == [720 + slot, 480]
        assert SettingsService(storage).load()[0].volumes["master"] == 35
    session.player.gold = 999
    assert saves.load(1)[0].player.gold == 10
    assert not list(tmp_path.glob("*.tmp"))


def test_encounter_step_progress_round_trips_and_old_cooldown_still_loads(tmp_path):
    storage = FileStorage(tmp_path)
    saves = SaveService(storage)
    session = GameSession(encounter_step_progress=19.5)
    saves.save(1, session)
    assert saves.load(1)[0].encounter_step_progress == 19.5

    raw = json.loads(storage.read("kr.save.1"))
    raw["encounters"] = {"cooldownSeconds": 3.5, "walkSecondsRemaining": 8.0}
    storage.write("kr.save.1", json.dumps(raw))
    loaded, _ = saves.load(1)
    assert loaded.encounter_cooldown == 3.5
    assert loaded.encounter_step_progress == 0

@pytest.mark.parametrize("corruption", [
    lambda d: d.update(schemaVersion=2),
    lambda d: d.update(schemaVersion=True),
    lambda d: d["player"].update(hp=41),
    lambda d: d["player"].update(level=True),
    lambda d: d["world"].update(position=[float('nan'), 50]),
    lambda d: d.update(inventory={"glimmer_potion": -1}),
    lambda d: d.update(savedAt="bad date"),
    lambda d: d.update(skills=[{}]),
])
def test_corrupt_slots_are_reported_without_overwriting_others(tmp_path, corruption):
    storage = FileStorage(tmp_path)
    saves = SaveService(storage)
    saves.save(1, GameSession())
    saves.save(2, GameSession())
    raw = json.loads(storage.read("kr.save.1"))
    corruption(raw)
    storage.write("kr.save.1", json.dumps(raw))
    slots = saves.list_slots()
    assert [slot["state"] for slot in slots] == ["error", "valid", "empty"]
    assert saves.load(2)[0].player.hp == 20


def test_invalid_json_and_empty_slots_do_not_crash_listing(tmp_path):
    storage = FileStorage(tmp_path)
    storage.write("kr.save.1", "{")
    assert SaveService(storage).list_slots()[0]["state"] == "error"
    with pytest.raises(ValueError):
        SaveService(storage).load(2)
    with pytest.raises(ValueError):
        SaveService(storage).save(0, GameSession())
    with pytest.raises(StorageError):
        storage.write("../../outside", "test")


def test_failed_write_preserves_previous_save(tmp_path):
    file = tmp_path / "not-a-directory"
    file.write_text("existing data")
    with pytest.raises(StorageError):
        SaveService(FileStorage(file)).save(1, GameSession())
    assert file.read_text() == "existing data"


def test_settings_validation_and_non_destructive_fallback(tmp_path):
    storage = FileStorage(tmp_path)
    service = SettingsService(storage)
    storage.write("kr.settings", '{"schemaVersion":999}')
    settings, notice = service.load()
    assert notice
    assert settings == Settings()
    assert json.loads(storage.read("kr.settings"))["schemaVersion"] == 999
    legacy = settings.to_dict()
    del legacy["defaultPlayerName"]
    legacy["volumes"]["master"] = 31
    storage.write("kr.settings", json.dumps(legacy))
    loaded, notice = service.load()
    assert not notice and loaded.default_player_name == "旅人" and loaded.volumes["master"] == 31
    settings.rebind("skill", "l")
    service.save(settings)
    assert service.load()[0].keys["skill"] == "l"
    with pytest.raises(ValueError):
        settings.rebind("skill", "w")
    with pytest.raises(ValueError):
        settings.rebind("skill", "escape")
