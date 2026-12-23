import pygame

from core.scenes import Scene
from systems.world import World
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
        (0, "初始區域", "父親倒在主角面前。"),
        (3, "離開要塞", "主角朝傳送門跑去。"),
        (6, "穿過傳送門", "身後的火光漸漸遠去。"),
        (8, "冒險區域", "主角抵達了冒險區域。"),
    )
    duration = 10
    run_start = 3.2
    fade_start = 6.2

    def __init__(self, app, walk_frames, finish):
        super().__init__(app)
        self.finish = finish
        self.elapsed = 0
        p = app.paint
        self.walk_frames = walk_frames
        father = p.image("tutorial-father.png")
        self.father = pygame.transform.scale(father, (244, 254))
        sprite = p.image("world-traveler.svg")
        self.fallback = pygame.transform.scale(sprite, (159, 189))
        if "opening" not in p.backgrounds:
            p.backgrounds["opening"] = self.build_backdrop()
        self.backdrop = p.backgrounds["opening"]
        self.shade = pygame.Surface(self.stage.size).convert()
        self.shade.fill("#100e14")
        self.arrival = None

    def build_arrival(self):
        world = World(self.app.content.load_map("ruined_city"))
        spawn = world.arrival_at("from_fortress")
        art_path = self.app.paint.assets / "world" / f"{world.props['art']}.png"
        art = pygame.image.load(str(art_path))
        view = pygame.Rect(0, 0, self.stage.w // 3, self.stage.h // 3)
        view.center = round(spawn[0]), round(spawn[1] - 32)
        view.clamp_ip(art.get_rect())
        result = pygame.transform.scale(art.subsurface(view), self.stage.size).convert()
        x, y = ((round(spawn[i] - view.topleft[i])) * 3 for i in range(2))
        cycle = self.walk_frames.get("down")
        sprite = cycle.idle if cycle else self.fallback
        pygame.draw.ellipse(result, "#191617", (x - 20, y - 7, 40, 14))
        result.blit(sprite, sprite.get_rect(midbottom=(x, y + 2)))
        return result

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
        if previous < 1.25 <= self.elapsed:
            self.app.audio.play("hurt")
        if previous < self.fade_start <= self.elapsed:
            self.app.audio.play("door")
        if self.run_start <= self.elapsed < self.fade_start:
            cycle = self.walk_frames.get("right")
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

    def draw_characters(self, canvas, beat):
        reduced = self.app.reduced_motion
        fall = self.elapsed >= 1 if reduced else max(0, min(1, (self.elapsed - .45) / .9))
        father = pygame.transform.rotate(self.father, 86 * fall)
        canvas.blit(father, father.get_rect(midbottom=(693 - round(88 * fall), self.ground_y + 1)))

        walk = int(beat >= 2) if reduced else max(0, min(1, (self.elapsed - self.run_start) / 3.0))
        direction = "left" if walk == 0 else "right"
        if direction in self.walk_frames:
            cycle = self.walk_frames[direction]
            sprite = cycle.sprite_at(self.elapsed - self.run_start) if not reduced and 0 < walk < 1 else cycle.idle
        else:
            sprite = self.fallback
        x = round(980 + (self.portal_x - 980) * walk)
        if beat < 3:
            canvas.blit(sprite, sprite.get_rect(midbottom=(x, self.ground_y + 1)))

    def render(self, canvas):
        p = self.app.paint
        elapsed = min(self.elapsed, self.duration)
        beat = sum(elapsed >= time for time, _, _ in self.beats) - 1
        _, place, caption = self.beats[beat]
        canvas.blit(self.backdrop, (0, 0))
        if beat == 3:
            if self.arrival is None:
                self.arrival = self.build_arrival()
            canvas.blit(self.arrival, self.stage.topleft)
            fade_progress = max(0, 1 - (elapsed - self.beats[3][0]) / 1.2)
        else:
            pygame.draw.ellipse(canvas, "#ce9e65", (self.portal_x - 50, 532, 100, 150), 4)
            self.draw_characters(canvas, beat)
            fade_progress = max(0, (elapsed - self.fade_start) / (self.beats[3][0] - self.fade_start))
        fade = 0 if self.app.reduced_motion else round(fade_progress * 255)
        if fade:
            self.shade.set_alpha(fade)
            canvas.blit(self.shade, self.stage.topleft)

        pygame.draw.polygon(canvas, T.GOLD, ((80, 32), (90, 43), (80, 54), (70, 43)))
        p.text(canvas, "制衡老王", (103, 25), 31, pixel=True, spacing=2)
        p.right_text(canvas, "序章  /  OPENING", 1852, 33, 22, T.MUTED)
        p.text(canvas, f"{beat + 1:02d}  /  {place}", (68, 914), 23, T.GOLD)
        p.text(canvas, caption, (68, 954), 39)
        for i in range(len(self.beats)):
            pygame.draw.rect(canvas, T.GOLD if i == beat else "#47363a", (1577 + 70 * i, 975, 58, 4))
        p.right_text(canvas, "Esc 跳過", 1852, 1019, 20, SOFT)
