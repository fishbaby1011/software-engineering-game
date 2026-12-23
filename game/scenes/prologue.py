import pygame

from core.scenes import Scene
from scenes.story import story_background
from ui import theme as T
from ui.journey import RULE, SOFT


class PrologueScene(Scene):
    """Subtitles that drift past before a new journey starts."""
    name = "prologue"
    # Seconds on screen and the team's text, broken at its punctuation.
    passages = (
        (7.5, ("那是一個戰亂的時期，", "在國家間的爭奪與制衡中達成了微妙的平衡")),
        (13.5, ("直到神跡第一次展現在人間，", "太陽高高懸掛在中央國家之上再也不落下，",
                "其君主與將士獲得了無所匹敵的力量，", "平衡不復存在，國家紛紛落陷")),
        (10, ("然而所有活人都被獻給賦予他們力量的神祇，", "所幸活著的人，視為被遺忘者，", "至今依然遭受獵殺")),
    )
    fade_seconds = 1.2
    drift_speed = 18
    line_height = 84
    # Left of the knight in the background.
    center = 740, 520
    skip_rect = pygame.Rect(1570, 984, 282, 64)

    def __init__(self, app, finish):
        super().__init__(app)
        self.finish = finish
        self.index = 0
        self.elapsed = 0
        self.texts = [self.build_text(lines) for _, lines in self.passages]

    def build_text(self, lines):
        image = pygame.Surface((1600, self.line_height * len(lines)), pygame.SRCALPHA)
        for row, line in enumerate(lines):
            for color, offset in (("#0c0a0c", 3), (T.TEXT, 0)):
                self.app.paint.center_text(image, line, 800 + offset, self.line_height * row + offset, 46, color, spacing=4)
        return image

    def next_passage(self):
        self.elapsed = 0
        if self.index + 1 < len(self.passages):
            self.index += 1
        else:
            self.finish()

    def update(self, dt):
        self.elapsed += dt
        if self.elapsed >= self.passages[self.index][0]:
            self.next_passage()

    def handle(self, event):
        inputs = self.app.input
        click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        if inputs.pressed(event, "cancel") or (
                click and self.skip_rect.collidepoint(self.app.viewport.point(event.pos))):
            self.finish()
        elif click or inputs.pressed(event, "confirm"):
            self.next_passage()

    def render(self, canvas):
        p = self.app.paint
        story_background(p, canvas)
        duration = self.passages[self.index][0]
        text = self.texts[self.index]
        drift, alpha = 0, 255
        if not self.app.reduced_motion:
            drift = round((duration / 2 - self.elapsed) * self.drift_speed)
            alpha = round(255 * max(0, min(1, self.elapsed / self.fade_seconds,
                                          (duration - self.elapsed) / self.fade_seconds)))
        text.set_alpha(alpha)
        canvas.blit(text, text.get_rect(center=(self.center[0], self.center[1] + drift)))
        p.text(canvas, "◆  制衡老王", (168, 54), 30, pixel=True)
        p.right_text(canvas, "前言  /  PROLOGUE", 1752, 62, 23, T.MUTED)
        pygame.draw.line(canvas, RULE, (168, 984), (1752, 984))
        for i in range(len(self.passages)):
            pygame.draw.rect(canvas, T.GOLD if i == self.index else "#47363a", (862 + 70 * i, 1018, 58, 4))
        p.text(canvas, "Enter 下一段", (168, 1002), 23, SOFT)
        p.right_text(canvas, "Esc 跳過", 1752, 1002, 23)
