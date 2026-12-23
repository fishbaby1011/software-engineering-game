import pygame
from core.scenes import Scene
from ui import theme as T
from ui.journey import RULE, SELECTED, SOFT


class DeathScene(Scene):
    name = "death"
    buttons = [pygame.Rect(660, 570, 600, 108), pygame.Rect(660, 706, 600, 100)]

    def __init__(self, app):
        super().__init__(app)
        self.selection = 0
        self.background = pygame.Surface(self.app.viewport.canvas.get_size())
        paint = self.app.paint
        paint.icon(self.background, "death-img.svg", (0, 0))
        dungeon = self.background.copy()
        paint.cover(dungeon, "death-img1.png", dungeon.get_rect())
        dungeon.set_alpha(48)
        self.background.blit(dungeon, (0, 0))
        overlay = pygame.Surface(self.background.get_size(), pygame.SRCALPHA)
        overlay.fill((11, 10, 12, 89))
        self.background.blit(overlay, (0, 0))

    def enter(self):
        self.app.audio.play("death")

    def exit(self):
        self.app.audio.stop("death")

    def choose(self):
        if self.selection == 0:
            self.app.new_game()
        else:
            self.app.return_to_menu()

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "cancel"):
            self.app.return_to_menu()
        elif inputs.pressed(event, "confirm"):
            self.choose()
        elif inputs.pressed(event, "up") or inputs.pressed(event, "down"):
            self.selection = 1 - self.selection
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            point = self.app.viewport.point(event.pos)
            for i, rect in enumerate(self.buttons):
                if rect.collidepoint(point):
                    self.selection = i
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        self.choose()
                    break

    def render(self, canvas):
        p = self.app.paint
        canvas.blit(self.background, (0, 0))
        pygame.draw.line(canvas, "#61472d", (874, 160), (1046, 160), 2)
        p.center_text(canvas, "G A M E  O V E R", 960, 198, 24, "#b69365", pixel=True)
        p.center_text(canvas, "你死了...", 960, 270, 144, pixel=True, spacing=8)
        p.center_text(canvas, "火光雖熄，旅途未盡。", 960, 454, 28, "#ae9d86")
        for i, (rect, label, key) in enumerate(zip(self.buttons, ("重新開始", "回到主選單"), ("Enter", "Esc"))):
            focused = i == self.selection
            color = T.GOLD if focused else T.MUTED
            p.panel(canvas, rect, T.GOLD if focused else "#68513a", SELECTED if focused else "#171310")
            if focused:
                p.icon(canvas, "death-img2.svg", (rect.x + 32, rect.centery - 12))
            p.text(canvas, label, (rect.x + (74 if focused else 32), rect.centery - 29), 40, color, pixel=True, spacing=4)
            p.text(canvas, key, (rect.right - 108, rect.centery - 15), 23, SOFT, pixel=True)
        pygame.draw.line(canvas, RULE, (900, 900), (1020, 900))
        p.center_text(canvas, "↑ ↓ 選擇     ·     Enter 確認", 960, 944, 23, SOFT)
