import pygame

from core.scenes import Scene
from ui import theme as T
from ui.journey import RULE, SOFT
from ui.painter import SIZE


class OpeningScene(Scene):
    name = "opening"
    stage = pygame.Rect(0, 98, 1920, 792)
    ground_y = 754
    portal_x = 1554
    skip_rect = pygame.Rect(1570, 998, 282, 60)
    beats = (
        (0, "初始區域", "主角從後面小道跑了出去。"),
        (3.4, "初始區域", "父親獨自留下，擋在傳送門前。"),
        (5.6, "敵襲", "國王軍的隊長走出了傳送門。"),
    )
    duration = 10.5
    run_start = .5
    run_time = 2.7
    captain_start = 5.8
    captain_time = 1.4
    fade_start = 8.6

    def __init__(self, app, walk_frames, finish):
        super().__init__(app)
        self.finish = finish
        self.elapsed = 0
        p = app.paint
        self.walk_frames = walk_frames
        father = p.image("tutorial-father.png")
        self.father = pygame.transform.scale(father, (244, 254))
        captain = p.image("captain.png", "battle")
        self.captain = pygame.transform.scale_by(captain, 400 / captain.get_height())
        sprite = p.image("world-traveler.svg")
        self.fallback = pygame.transform.scale(sprite, (159, 189))
        if "opening" not in p.backgrounds:
            p.backgrounds["opening"] = self.build_backdrop()
        self.backdrop = p.backgrounds["opening"]
        self.shade = pygame.Surface(self.stage.size).convert()
        self.shade.fill("#100e14")

    def build_backdrop(self):
        p = self.app.paint
        background = pygame.Surface(SIZE).convert()
        background.fill("#121016")
        background.set_clip(self.stage)
        p.cover(background, "menu-img.png", (-350, -320, 2600, 1451))
        p.gradient(background, self.stage, "#100d12", [(0, .16), (.65, .14), (1, .38)])
        self.draw_portal(background)
        background.fill("#171218", (0, self.ground_y, SIZE[0], self.stage.bottom - self.ground_y))
        for row, y in enumerate(range(self.ground_y + 5, self.stage.bottom, 45)):
            for index, x in enumerate(range(-87 if row % 2 else 0, SIZE[0], 172)):
                color = ((45, 32, 35), (49, 34, 37), (43, 30, 35))[(index + row) % 3]
                pygame.draw.rect(background, color, (x + 3, y, 164, 37))
                pygame.draw.line(background, "#4b302f", (x + 7, y + 3), (x + 163, y + 3), 2)
        pygame.draw.line(background, "#8f6247", (0, self.ground_y), (SIZE[0], self.ground_y), 3)
        background.set_clip(None)
        pygame.draw.line(background, RULE, (0, self.stage.top - 1), (SIZE[0], self.stage.top - 1))
        pygame.draw.line(background, RULE, (0, self.stage.bottom), (SIZE[0], self.stage.bottom))
        return background

    def draw_portal(self, canvas):
        p = self.app.paint
        x, y = self.portal_x, 374
        rise = self.ground_y - y
        outline = ((-148, rise), (-148, 98), (-126, 98), (-126, 62), (-101, 62), (-101, 31),
                   (-69, 31), (-69, 0), (62, 0), (62, 28), (91, 28), (91, 55), (118, 55),
                   (118, 91), (140, 91), (140, rise))
        pygame.draw.polygon(canvas, "#231821", [(x + dx, y + dy) for dx, dy in outline])
        pygame.draw.rect(canvas, "#54392e", (x - 132, y + 103, 32, rise - 103))
        pygame.draw.rect(canvas, "#775342", (x - 122, y + 104, 12, rise - 104))
        pygame.draw.rect(canvas, "#543d35", (x + 92, y + 100, 32, rise - 100))
        pygame.draw.rect(canvas, "#3c2929", (x + 98, y + 100, 16, rise - 100))
        pygame.draw.rect(canvas, "#8d624e", (x - 58, y + 14, 116, 23))
        pygame.draw.rect(canvas, "#67493d", (x - 88, y + 42, 34, 25))
        pygame.draw.rect(canvas, "#604438", (x + 52, y + 40, 29, 26))
        pygame.draw.rect(canvas, "#1a131a", (x - 95, y + 115, 185, rise - 115))
        pygame.draw.rect(canvas, "#1a131a", (x - 78, y + 76, 154, 57))
        pygame.draw.rect(canvas, "#1a131a", (x - 48, y + 52, 95, 34))
        for seam in range(y + 117, self.ground_y, 43):
            pygame.draw.line(canvas, "#372527", (x - 132, seam), (x - 100, seam), 2)
            pygame.draw.line(canvas, "#372527", (x + 91, seam), (x + 125, seam), 2)
        p.gradient(canvas, (x - 95, y + 119, 185, rise - 119),
                   "#e1a55d", [(0, 0), (.45, .06), (.76, .28), (1, .86)])

    def update(self, dt):
        previous = self.elapsed
        self.elapsed += dt
        if self.elapsed >= self.duration:
            self.finish()
            return
        if previous < self.captain_start <= self.elapsed:
            self.app.audio.play("door")
        if self.run_start <= self.elapsed < self.run_start + self.run_time:
            cycle = self.walk_frames.get("left")
            if cycle and cycle.landed(previous - self.run_start if previous >= self.run_start else None,
                                      self.elapsed - self.run_start):
                self.app.audio.play("step")

    def handle(self, event):
        inputs = self.app.input
        if inputs.pressed(event, "confirm") or inputs.pressed(event, "cancel"):
            self.finish()
        elif (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
              and self.skip_rect.collidepoint(self.app.viewport.point(event.pos))):
            self.finish()

    def progress(self, start, length, beat):
        """How far a movement has gone; with reduced motion it is done once its beat is over."""
        if self.app.reduced_motion:
            return int(self.elapsed >= beat)
        return max(0, min(1, (self.elapsed - start) / length))

    def draw_characters(self, canvas):
        turned = self.elapsed >= self.beats[1][0]
        father = self.father if turned else pygame.transform.flip(self.father, True, False)
        canvas.blit(father, father.get_rect(midbottom=(900, self.ground_y + 1)))

        run = self.progress(self.run_start, self.run_time, self.beats[1][0])
        if run < 1:
            cycle = self.walk_frames.get("left")
            if cycle is None:
                sprite = self.fallback
            else:
                sprite = cycle.sprite_at(self.elapsed - self.run_start) if run > 0 else cycle.idle
            canvas.blit(sprite, sprite.get_rect(midbottom=(round(680 - 800 * run), self.ground_y + 1)))

        step = self.progress(self.captain_start, self.captain_time, self.beats[2][0])
        if step > 0:
            # He fades in out of the portal's light while stepping forward.
            self.captain.set_alpha(round(255 * min(1, step * 2)))
            canvas.blit(self.captain, self.captain.get_rect(
                midbottom=(round(self.portal_x - 270 * step), self.ground_y + 1)))

    def render(self, canvas):
        p = self.app.paint
        elapsed = min(self.elapsed, self.duration)
        beat = sum(elapsed >= time for time, _, _ in self.beats) - 1
        _, place, caption = self.beats[beat]
        canvas.blit(self.backdrop, (0, 0))
        pygame.draw.ellipse(canvas, "#ce9e65", (self.portal_x - 50, 532, 100, 150), 4)
        self.draw_characters(canvas)
        fade = max(0, elapsed - self.fade_start) / (self.duration - self.fade_start)
        if fade and not self.app.reduced_motion:
            self.shade.set_alpha(round(fade * 255))
            canvas.blit(self.shade, self.stage.topleft)

        pygame.draw.polygon(canvas, T.GOLD, ((80, 32), (90, 43), (80, 54), (70, 43)))
        p.text(canvas, "制衡老王", (103, 25), 31, pixel=True, spacing=2)
        p.right_text(canvas, "序章  /  OPENING", 1852, 33, 22, T.MUTED)
        p.text(canvas, f"{beat + 1:02d}  /  {place}", (68, 914), 23, T.GOLD)
        p.text(canvas, caption, (68, 954), 39)
        for i in range(len(self.beats)):
            pygame.draw.rect(canvas, T.GOLD if i == beat else "#47363a", (1647 + 70 * i, 975, 58, 4))
        p.right_text(canvas, "Esc 跳過", 1852, 1019, 20, SOFT)
