from dataclasses import replace

import pygame

from core.scenes import Scene
from domain.items import POTION
from domain.session import GameSession, STARTING_HP
from scenes.battle import BattleScene, battle_background, draw_health, draw_heart
from scenes.inventory import InventoryScene
from ui import theme as T
from ui.journey import RULE, SOFT


LESSONS = {
    "intro": ("「出發前，先和我練習一場吧。」", "「準備好就按 FIGHT，我會先教你躲開彈幕。」",
              "新手實戰・和父親一起練習"),
    "dodge": ("「用方向鍵移動紅色的心。」", "「往上或往下，避開橫著飛過來的彈幕。」", "教學 01 / 05・躲開彈幕"),
    "fight": ("「避得好。現在按 FIGHT，試著出招。」", "「等游標進入金色區域，再按一次確認。」", "教學 02 / 05・第一次攻擊"),
    "aim": ("「看準金色區域再按攻擊。」", "", "教學 02 / 05・第一次攻擊"),
    "item": ("「剛才的反擊擦傷了你。看看血量。」", "「選 ITEM 打開背包，試試低級回復藥水。」", "教學 03 / 05・打開背包"),
    "finish": ("「好，血量回滿了。看到右下角了嗎？」", "「現在再按一次 FIGHT，就練完囉。」", "教學 05 / 05・收尾"),
    "complete": ("「做得好！這次你是自己打完的。」", "「下次卡住也別急，一步一步來就好。」", "新手教學完成"),
}


class TutorialScene(Scene):
    name = "tutorial"
    arena = pygame.Rect(1202, 574, 510, 133)
    aim_bar = pygame.Rect(520, 653, 880, 36)
    exit_button = pygame.Rect(1452, 998, 300, 52)
    dodge_seconds = 4.4

    def __init__(self, app, finish):
        super().__init__(app)
        self.finish = finish
        self.practice = GameSession(player=replace(app.session.player, hp=STARTING_HP, max_hp=STARTING_HP),
                                    map_id=app.session.map_id, inventory={POTION: 1})
        self.background = battle_background(app.paint)
        self.father = pygame.transform.scale(app.paint.image("tutorial-father.png"), (339, 352))
        self.heart = pygame.Vector2()
        self.restart()

    def set_phase(self, phase, notice=""):
        self.phase = phase
        self.elapsed = 0
        self.notice = notice
        self.app.input.clear()

    def restart(self):
        self.practice.player.hp = self.practice.player.max_hp
        self.practice.inventory[POTION] = 1
        self.set_phase("intro")

    def start_dodge(self, notice=""):
        self.set_phase("dodge", notice)
        self.heart.update(self.arena.left + 110, self.arena.top + 97)
        self.moved = self.hit = False

    def projectiles(self):
        y = self.arena.top + 97
        for index in range(4):
            x = self.arena.right + 10 + index * 77 - self.elapsed * 205
            if self.arena.left - 10 <= x <= self.arena.right + 10:
                yield round(x), y

    def update(self, dt):
        self.elapsed += dt
        if self.phase == "aim" and self.elapsed >= BattleScene.aim_duration:
            self.set_phase("fight", "游標滑過了，再按 FIGHT 試一次。")
        if self.phase != "dodge":
            return
        inputs = self.app.input
        direction = pygame.Vector2(int(inputs.held("right")) - int(inputs.held("left")),
                                   int(inputs.held("down")) - int(inputs.held("up")))
        if direction.length_squared():
            self.heart += direction.normalize() * (280 * dt)
            inner = self.arena.inflate(-30, -30)
            self.heart.x = max(inner.left, min(inner.right, self.heart.x))
            self.heart.y = max(inner.top, min(inner.bottom, self.heart.y))
            self.moved = True
        if not self.hit and any(self.heart.distance_squared_to(point) < 20 ** 2 for point in self.projectiles()):
            self.hit = True
            self.app.audio.play("hurt")
            self.notice = "被彈幕碰到了。試著先往上移動。"
        if self.elapsed >= self.dodge_seconds:
            if self.hit or not self.moved:
                self.start_dodge("再試一次，往上離開彈幕行進的路線。")
            else:
                self.set_phase("fight")

    def open_bag(self):
        def healed():
            self.app.stack.pop()
            self.set_phase("finish")

        self.app.stack.push(InventoryScene(self.app, self.practice, healed))

    def activate(self):
        if self.phase == "intro":
            self.start_dodge()
        elif self.phase == "fight":
            self.set_phase("aim")
        elif self.phase == "aim":
            timing = abs(self.elapsed / BattleScene.aim_duration - .5)
            if timing <= BattleScene.good_timing:
                self.app.audio.play("heavy")
                self.practice.player.hp -= 8
                self.set_phase("item")
            else:
                self.set_phase("fight", "還沒打中金色區域，再按 FIGHT 試一次。")
        elif self.phase == "item":
            self.open_bag()
        elif self.phase == "finish":
            self.app.audio.play("attack")
            self.set_phase("complete")

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "cancel"):
            self.finish()
        elif inputs.pressed(event, "confirm"):
            if self.phase == "complete":
                self.finish()
            else:
                self.activate()
        elif self.phase == "complete" and event.type == pygame.KEYDOWN and event.key == pygame.K_r:
            self.restart()
        elif self.phase in ("fight", "aim", "finish") and inputs.pressed(event, "attack"):
            self.activate()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            point = self.app.viewport.point(event.pos)
            command = 2 if self.phase == "item" else 0
            if self.exit_button.collidepoint(point):
                self.finish()
            elif (self.phase == "aim" and BattleScene.dialogue_box.collidepoint(point)
                  or BattleScene.commands[command].collidepoint(point)):
                if self.phase == "complete":
                    self.restart()
                else:
                    self.activate()

    def draw_dialogue(self, canvas):
        p = self.app.paint
        box = BattleScene.dialogue_box
        canvas.fill("#141112", box)
        pygame.draw.rect(canvas, T.TEXT, box, 3)
        pygame.draw.rect(canvas, T.LINE, box.inflate(-12, -12), 1)
        line, reply, label = LESSONS[self.phase]
        p.text(canvas, "＊", (210, 582), 44, T.GOLD, pixel=True)
        p.text(canvas, line, (294, 583), 36, pixel=True, spacing=2)
        if self.phase == "aim":
            p.panel(canvas, self.aim_bar, RULE, T.BG)
            zone_width = round(self.aim_bar.w * 2 * BattleScene.good_timing)
            pygame.draw.rect(canvas, T.GOLD, self.aim_bar.inflate(zone_width - self.aim_bar.w, -4))
            x = self.aim_bar.x + round(self.aim_bar.w * self.elapsed / BattleScene.aim_duration)
            pygame.draw.rect(canvas, T.TEXT, (x - 3, self.aim_bar.y - 7, 6, 50))
        else:
            p.text(canvas, self.notice or reply, (294, 649), 35, T.ERROR if self.notice else T.TEXT,
                   pixel=True, spacing=2)
        if self.phase == "dodge":
            p.panel(canvas, self.arena, T.BORDER, T.BG)
            clip = canvas.get_clip()
            canvas.set_clip(self.arena.inflate(-4, -4).clip(clip))
            for x, y in self.projectiles():
                pygame.draw.rect(canvas, "#624637", (x, y - 2, 25, 5), border_radius=2)
                pygame.draw.circle(canvas, T.ERROR, (x, y), 7)
            draw_heart(canvas, self.heart)
            canvas.set_clip(clip)
        tag = p.text_image(label, 20, SOFT, spacing=2)
        tag_rect = tag.get_rect(topright=(1707, 718))
        pygame.draw.rect(canvas, T.GOLD, (tag_rect.x - 14, 730, 6, 6))
        canvas.blit(tag, tag_rect)

    def draw_commands(self, canvas):
        p = self.app.paint
        active = 2 if self.phase == "item" else 0
        for i, (rect, (label, description, icon)) in enumerate(zip(BattleScene.commands, BattleScene.labels)):
            selected = i == active and self.phase not in ("dodge", "aim")
            p.panel(canvas, rect, T.GOLD if selected else RULE, T.HOVER if selected else "#141112")
            x = rect.x + 32
            if selected:
                p.icon(canvas, "death-img2.svg", (x, rect.centery - 12))
                x += 42
            p.icon(canvas, icon, (x, rect.centery - 16))
            replay = selected and self.phase == "complete"
            p.text(canvas, "重玩教學" if replay else label, (x + 56, rect.y + 24), 35 if replay else 48,
                   T.GOLD if selected else SOFT, pixel=True, spacing=4)
            if not replay:
                p.right_text(canvas, description, rect.right - 32, rect.y + 38, 22, T.GOLD if selected else SOFT)

    def render(self, canvas):
        p = self.app.paint
        canvas.blit(self.background, (0, 0))
        p.icon(canvas, "battle-flame.svg", (168, 58))
        p.text(canvas, "制衡老王", (201, 48), 30, pixel=True, spacing=3)
        pygame.draw.line(canvas, RULE, (350, 70), (414, 70))
        p.text(canvas, "地城深處", (432, 53), 22, SOFT, spacing=3)
        if self.phase == "complete":
            heading = "練習完成"
        elif self.phase in ("item", "finish"):
            heading = "第 02 回合"
        else:
            heading = "第 01 回合"
        p.right_text(canvas, heading, 1752, 53, 24)
        canvas.blit(self.father, (791, 115))
        pygame.draw.line(canvas, T.BORDER, (800, 500), (856, 500))
        p.text(canvas, "父親", (874, 480), 32, pixel=True, spacing=5)
        p.text(canvas, "練習結束" if self.phase == "complete" else "陪你練習", (960, 487), 20, SOFT, spacing=2)
        pygame.draw.line(canvas, T.BORDER, (1065, 500), (1121, 500))
        self.draw_dialogue(canvas)
        player = self.practice.player
        name = p.ellipsize(player.name, 198, 36, pixel=True)
        name_rect = p.text(canvas, name, (168, 799), 36, pixel=True, spacing=2)
        level = p.text(canvas, f"等級 {player.level:02d}", (name_rect.right + 32, 809), 28, T.MUTED, pixel=True)
        pygame.draw.line(canvas, T.LINE, (level.right + 32, 813), (level.right + 32, 837))
        p.text(canvas, "狀態良好", (level.right + 64, 813), 22, SOFT)
        draw_health(p, canvas, player)
        self.draw_commands(canvas)
        if self.phase == "complete":
            hint = "Enter 繼續冒險    R 重玩"
        elif self.phase == "dodge":
            hint = "方向鍵  移動"
        else:
            hint = "Enter 確認"
        p.text(canvas, hint, (168, 1010), 20, SOFT)
        p.right_text(canvas, "繼續冒險  →" if self.phase == "complete" else "Esc 跳過教學",
                     1752, 1010, 20, T.GOLD)
