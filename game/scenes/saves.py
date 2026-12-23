from datetime import datetime
import pygame
from core.scenes import Scene
from adapters.storage import StorageError
from scenes.common import ConfirmScene
from ui import theme as T
from ui.journey import BACK, RULE, SELECTED, SOFT, footer, heading, map_name, play_time
from domain.session import identifier
from systems.world import properties


class SaveSlotsScene(Scene):
    name = "saves"
    back_rect = BACK
    preview = pygame.Rect(1202, 340, 550, 510)
    preview_action = pygame.Rect(1242, 751, 470, 76)

    def __init__(self, app, mode="load"):
        super().__init__(app)
        self.mode = mode
        self.selection = 0
        self.cards = [pygame.Rect(168, 340 + i * 178, 978, 154) for i in range(3)]
        self.tabs = [pygame.Rect(696, 259, 200, 55), pygame.Rect(916, 259, 200, 55)]

    def enter(self):
        self.refresh()

    def refresh(self):
        self.slots = self.app.saves.list_slots()
        sessions = [slot["session"] for slot in self.slots if slot["state"] == "valid"]
        if self.app.session:
            sessions.append(self.app.session)
        self.previews = {}
        for map_id in {session.map_id for session in sessions}:
            try:
                name = properties(self.app.content.load_map(map_id)).get("art")
                if identifier(name):
                    self.app.paint.image(f"{name}.png", "world")
                    self.previews[map_id] = f"{name}.png"
            except (OSError, ValueError, pygame.error):
                continue

    @property
    def can_save(self):
        scenes = self.app.stack.scenes
        return (self.app.session is not None and not any(scene.name == "battle" for scene in scenes)
                and any(scene.name == "world" and scene.dialogue is None for scene in scenes))

    def activate(self):
        if self.selection == 3:
            self.app.stack.pop()
            return
        info = self.slots[self.selection]
        slot = info["slot"]
        if self.mode == "save":
            if not self.can_save:
                self.app.toast("請回到探索狀態再存檔。", error=True)
                return
            def save():
                try:
                    self.app.saves.save(slot, self.app.session)
                    self.app.dirty = False
                    self.refresh()
                    self.app.toast(f"已儲存至欄位 {slot}。")
                except (StorageError, ValueError) as error:
                    self.app.toast(str(error), error=True)
            if info["state"] != "empty":
                self.app.stack.push(ConfirmScene(self.app, "覆寫這個存檔？", f"欄位 {slot} 的原進度將被目前旅程取代。", save))
            else:
                save()
        else:
            if info["state"] != "valid":
                self.app.toast("這個欄位尚無存檔。" if info["state"] == "empty" else info["message"], error=True)
                return
            def load():
                try:
                    session, _ = self.app.saves.load(slot)
                    self.app.load_session(session)
                    self.app.toast(f"已讀取欄位 {slot}。")
                except (ValueError, StorageError, OSError) as error:
                    self.app.toast(f"無法讀取：{error}", error=True)
            if self.app.dirty:
                self.app.stack.push(ConfirmScene(self.app, "讀取存檔？", "目前尚未儲存的旅程將被取代。", load))
            else:
                load()

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "cancel"):
            self.app.stack.pop()
        elif inputs.pressed(event, "up"):
            self.selection = (self.selection - 1) % 4
        elif inputs.pressed(event, "down"):
            self.selection = (self.selection + 1) % 4
        elif inputs.pressed(event, "left") or inputs.pressed(event, "right"):
            if self.can_save:
                self.mode = "save" if self.mode == "load" else "load"
        elif inputs.pressed(event, "confirm"):
            self.activate()
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            point = self.app.viewport.point(event.pos)
            click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            for i, rect in enumerate(self.cards + [self.back_rect]):
                if rect.collidepoint(point):
                    self.selection = i
                    if click:
                        self.activate()
                    return
            if click and self.selection < 3 and self.preview_action.collidepoint(point):
                self.activate()
                return
            if click and self.app.session:
                for i, rect in enumerate(self.tabs):
                    if rect.collidepoint(point):
                        if i == 0 and not self.can_save:
                            self.app.toast("請結束對話後再存檔。")
                        else:
                            self.mode = "save" if i == 0 else "load"
                        return

    def render(self, canvas):
        p = self.app.paint
        saving = self.mode == "save"
        heading(p, canvas, "存檔" if saving else "讀取存檔", "SAVE GAME" if saving else "LOAD GAME", pixel=False)
        p.text(canvas, "選擇欄位，記錄這段旅程。" if saving else "選擇欄位，繼續這段旅程。", (168, 260), 28, SOFT)
        if self.app.session:
            for i, label in enumerate(("儲存進度", "讀取進度")):
                p.button(canvas, self.tabs[i], label, saving == (i == 0), i == 1 or self.can_save, size=23)
        for i, info in enumerate(self.slots):
            rect = self.cards[i]
            selected = i == self.selection
            p.panel(canvas, rect, T.GOLD if selected else RULE, SELECTED if selected else T.PANEL)
            p.text(canvas, f"{i + 1:02d}", (198, rect.y + 35), 48, T.GOLD if selected else SOFT, pixel=True)
            pygame.draw.line(canvas, RULE, (300, rect.y + 26), (300, rect.y + 128))
            if info["state"] == "valid":
                session = info["session"]
                p.text(canvas, map_name(session), (332, rect.y + 23), 34)
                name = p.ellipsize(session.player.name, 435, 24)
                p.text(canvas, f"{name}  ·  等級 {session.player.level:02d}", (332, rect.y + 83), 24, SOFT)
                p.right_text(canvas, f"{play_time(session)}  /  手動存檔", 1116, rect.y + 91, 21, SOFT)
            else:
                empty = info["state"] == "empty"
                p.text(canvas, "尚無存檔" if empty else "無法讀取存檔", (332, rect.y + 23), 34, T.MUTED if empty else T.ERROR)
                detail = ("建立新的旅程紀錄" if saving else "從遊戲內的暫停選單存檔") if empty else info["message"]
                p.wrap(canvas, detail, (332, rect.y + 83), 690, 24, SOFT)
                if empty:
                    p.right_text(canvas, "空白欄位", 1116, rect.y + 91, 21, SOFT)
        p.panel(canvas, self.preview, RULE)
        if self.selection < 3:
            info = self.slots[self.selection]
            session = info.get("session")
            p.text(canvas, f"已選取  /  欄位 {self.selection + 1:02d}", (1242, 373), 25, T.GOLD)
            if session or self.can_save:
                preview_session = session or self.app.session
                preview_art = self.previews.get(preview_session.map_id)
                if preview_art:
                    p.cover(canvas, preview_art, (1242, 430, 470, 180), "world")
                else:
                    p.cover(canvas, "dungeon-img.png", (1242, 430, 470, 180))
            else:
                pygame.draw.rect(canvas, T.BG, (1242, 430, 470, 180))
            if session:
                title = map_name(session)
                date = datetime.fromisoformat(info["savedAt"]).strftime("%Y/%m/%d %H:%M")
                description = "將以目前進度覆寫此欄位。" if saving else f"儲存時間  {date}"
            else:
                title = "空白欄位" if info["state"] == "empty" else "存檔無法讀取"
                description = "將在此欄位儲存目前進度。" if saving else "請選擇一個可讀取的存檔。"
            p.text(canvas, title, (1242, 632), 34, pixel=True)
            p.wrap(canvas, description, (1242, 690), 470, 24, T.MUTED)
            if saving or session:
                p.text(canvas, "Enter  儲存遊戲" if saving else "Enter  讀取遊戲", (1242, 765), 29, T.GOLD)
        if saving:
            p.text(canvas, "儲存時請勿關閉遊戲。", (168, 882), 24, SOFT)
        if self.selection == 3:
            pygame.draw.rect(canvas, SELECTED, BACK)
        hint = "↑ ↓ 選擇欄位    ·    Enter 確認"
        if self.can_save:
            hint += "    ·    ← → 切換存讀檔"
        footer(p, canvas, hint, "Esc 返回暫停" if self.app.session else "Esc 返回主選單")
