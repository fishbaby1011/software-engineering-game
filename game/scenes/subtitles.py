import pygame

from core.scenes import Scene
from scenes.story import story_background
from ui import theme as T
from ui.journey import RULE, SOFT


def draw_sun(canvas, center, radius):
    """A sun in blocks as coarse as the background's."""
    block = 8
    size = radius // block * 2 + 2
    image = pygame.Surface((size, size), pygame.SRCALPHA)
    for color, share in (("#e8a350", 1), ("#f2bf6d", .76), ("#fbdc9a", .52), ("#fff6df", .28)):
        pygame.draw.circle(image, color, (size // 2, size // 2), radius / block * share)
    image = pygame.transform.scale_by(image, block)
    canvas.blit(image, image.get_rect(center=center))


class SubtitleScene(Scene):
    """Passages that drift past between two parts of the story."""
    name = "subtitles"
    fade_seconds = 1.2
    drift_speed = 18
    line_height = 84
    # Left of the knight in the background.
    center = 740, 520
    skip_rect = pygame.Rect(1570, 984, 282, 64)

    def __init__(self, app, passages, finish, tag, bright=False):
        super().__init__(app)
        self.passages = passages
        self.finish = finish
        self.tag = tag
        self.bright = bright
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

    def draw_background(self, canvas):
        p = self.app.paint
        if not self.bright:
            story_background(p, canvas)
            return
        if "sunrise" not in p.backgrounds:
            background = pygame.Surface(canvas.get_size()).convert()
            p.cover(background, "menu-img.png", (-211, -379, 2200, 1645))
            draw_sun(background, (1010, 210), 104)
            p.gradient(background, background.get_rect(), "#ffd58a", [(0, .3), (.45, .1), (1, 0)])
            p.gradient(background, background.get_rect(), T.BG, [(0, .08), (.35, .42), (1, .6)])
            p.backgrounds["sunrise"] = background
        canvas.blit(p.backgrounds["sunrise"], (0, 0))

    def render(self, canvas):
        p = self.app.paint
        self.draw_background(canvas)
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
        p.right_text(canvas, self.tag, 1752, 62, 23, T.MUTED)
        pygame.draw.line(canvas, RULE, (168, 984), (1752, 984))
        if len(self.passages) > 1:
            for i in range(len(self.passages)):
                pygame.draw.rect(canvas, T.GOLD if i == self.index else "#47363a", (862 + 70 * i, 1018, 58, 4))
        p.text(canvas, "Enter 下一段" if self.index + 1 < len(self.passages) else "Enter 繼續", (168, 1002), 23, SOFT)
        p.right_text(canvas, "Esc 跳過", 1752, 1002, 23)


class PrologueScene(SubtitleScene):
    name = "prologue"
    # Seconds on screen and the team's text, broken at its punctuation.
    script = (
        (7.5, ("那是一個戰亂的時期，", "在國家間的爭奪與制衡中達成了微妙的平衡")),
        (13.5, ("直到神跡第一次展現在人間，", "太陽高高懸掛在中央國家之上再也不落下，",
                "其君主與將士獲得了無所匹敵的力量，", "平衡不復存在，國家紛紛落陷")),
        (10, ("然而所有活人都被獻給賦予他們力量的神祇，", "所幸活著的人，視為被遺忘者，", "至今依然遭受獵殺")),
    )

    def __init__(self, app, finish):
        super().__init__(app, self.script, finish, "前言  /  PROLOGUE")


class EndingScene(Scene):
    """The traveler raises the blade and the sun washes the picture out."""
    name = "ending"
    white_seconds = 6
    duration = 11

    def __init__(self, app, finish):
        super().__init__(app)
        self.finish = finish
        self.elapsed = 0
        size = app.viewport.canvas.get_size()
        self.background = pygame.Surface(size).convert()
        app.paint.cover(self.background, "menu-img.png", (-211, -379, 2200, 1645))
        self.light = pygame.Surface(size).convert()
        self.light.fill("#fffaf0")

    def update(self, dt):
        self.elapsed += dt
        if self.elapsed >= self.duration:
            self.finish()

    def handle(self, event):
        inputs = self.app.input
        if (inputs.pressed(event, "confirm") or inputs.pressed(event, "cancel")
                or event.type == pygame.MOUSEBUTTONDOWN and event.button == 1):
            if self.elapsed < self.white_seconds:
                self.elapsed = self.white_seconds
            else:
                self.finish()

    def render(self, canvas):
        p = self.app.paint
        progress = min(1, self.elapsed / self.white_seconds)
        if self.app.reduced_motion:
            progress = int(progress)
        canvas.blit(self.background, (0, 0))
        if progress < 1:
            draw_sun(canvas, (620, 190), round(150 * (1 + 2.2 * progress)))
            p.panel(canvas, (430, 880, 1060, 92), RULE, T.BG)
            p.center_text(canvas, "你對著太陽，舉起了弒王之刃。", 960, 902, 34)
        self.light.set_alpha(round(255 * progress ** 2))
        canvas.blit(self.light, (0, 0))
        if progress == 1:
            p.center_text(canvas, "感謝遊玩", 960, 440, 96, "#6b4a22", pixel=True, spacing=12)
            p.center_text(canvas, "制衡老王 · King's Restraint", 960, 590, 30, "#8a6a40")
            p.center_text(canvas, "Enter 繼續", 960, 980, 24, "#8a6a40")
