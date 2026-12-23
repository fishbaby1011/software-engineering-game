from pathlib import Path
import json
import pygame
from ui import theme as T

SIZE = (1920, 1080)


class Painter:
    def __init__(self, assets):
        self.assets = Path(assets)
        self.fonts = {}
        self.images = {}
        self.backgrounds = {}
        self.text_cache = {}
        self.pixel_codepoints = set(json.loads((self.assets / "fonts" / "DotGothic16-coverage.json").read_text()))

    def font(self, size, pixel=False, weight="regular"):
        key = (size, pixel, weight)
        if key not in self.fonts:
            filename = "DotGothic16.ttf" if pixel else {
                "regular": "NotoSansTC.ttf", "medium": "NotoSansTC-Medium.ttf", "bold": "NotoSansTC-Bold.ttf"
            }[weight]
            self.fonts[key] = pygame.font.Font(str(self.assets / "fonts" / filename), size)
        return self.fonts[key]

    def text_image(self, value, size, color, pixel=False, spacing=0, weight="regular"):
        key = (str(value), size, color, pixel, spacing, weight)
        if key not in self.text_cache:
            font = self.font(size, pixel, weight)
            # DotGothic16 does not contain every Traditional Chinese character.
            # Keep design glyphs exact; use the bundled TC face when needed.
            missing_glyphs = pixel and any(ord(char) not in self.pixel_codepoints for char in str(value))
            if spacing:
                fallback = self.font(size, False, weight) if missing_glyphs else font
                baseline = max(font.get_ascent(), fallback.get_ascent())
                chars = []
                for char in str(value):
                    use_pixel = pixel and ord(char) in self.pixel_codepoints
                    face = font if use_pixel else fallback
                    chars.append((face.render(char, not use_pixel, color), baseline - face.get_ascent()))
                width = max(1, sum(char.get_width() for char, _ in chars) + spacing * (len(chars) - 1))
                height = max((char.get_height() + y for char, y in chars), default=font.get_height())
                result = pygame.Surface((width, height), pygame.SRCALPHA)
                x = 0
                for char, y in chars:
                    result.blit(char, (x, y))
                    x += char.get_width() + spacing
            else:
                if missing_glyphs:
                    font = self.font(size, False, weight)
                result = font.render(str(value), not pixel or missing_glyphs, color)
            if len(self.text_cache) > 600:
                self.text_cache.clear()
            self.text_cache[key] = result
        return self.text_cache[key]

    def text(self, canvas, value, pos, size=28, color=T.TEXT, pixel=False, spacing=0, weight="regular"):
        label = self.text_image(value, size, color, pixel, spacing, weight)
        canvas.blit(label, pos)
        return label.get_rect(topleft=pos)

    def ellipsize(self, value, width, size, pixel=False):
        font = self.font(size, pixel and all(ord(char) in self.pixel_codepoints for char in value + "…"))
        if font.size(value)[0] <= width:
            return value
        while value and font.size(value + "…")[0] > width:
            value = value[:-1]
        return value + "…"

    def wrap(self, canvas, text, pos, width, size=30, color=T.TEXT):
        x, y = pos
        line = ""
        font = self.font(size)
        for char in text:
            if char == "\n" or font.size(line + char)[0] > width:
                self.text(canvas, line, (x, y), size, color)
                y += int(size * 1.6)
                line = "" if char == "\n" else char
            else:
                line += char
        if line:
            self.text(canvas, line, (x, y), size, color)
        return y + int(size * 1.6)

    def image(self, name, section="figma"):
        key = (section, name)
        if key not in self.images:
            self.images[key] = pygame.image.load(str(self.assets / section / name)).convert_alpha()
        return self.images[key]

    def icon(self, canvas, name, pos):
        image = self.image(name)
        canvas.blit(image, pos)

    def cover(self, canvas, name, rect, section="figma"):
        rect = pygame.Rect(rect)
        key = (section, name, rect.size)
        if key not in self.images:
            source = self.image(name, section)
            scale = max(rect.w / source.get_width(), rect.h / source.get_height())
            size = (round(source.get_width() * scale), round(source.get_height() * scale))
            scaled = pygame.transform.scale(source, size)
            crop = pygame.Rect((size[0] - rect.w) // 2, (size[1] - rect.h) // 2, *rect.size)
            self.images[key] = scaled.subsurface(crop).copy()
        canvas.blit(self.images[key], rect.topleft)

    def right_text(self, canvas, value, right, y, size, color=T.MUTED, pixel=False):
        label = self.text_image(value, size, color, pixel)
        canvas.blit(label, (right - label.get_width(), y))

    def center_text(self, canvas, value, center, y, size, color=T.TEXT, pixel=False, spacing=0):
        label = self.text_image(value, size, color, pixel, spacing)
        canvas.blit(label, (center - label.get_width() // 2, y))

    def gradient(self, canvas, rect, color, stops, horizontal=False):
        rect = pygame.Rect(rect)
        overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
        length = rect.w if horizontal else rect.h
        for n in range(length):
            progress = n / max(1, length - 1)
            for (a, opacity_a), (b, opacity_b) in zip(stops, stops[1:]):
                if a <= progress <= b:
                    opacity = opacity_a + (opacity_b - opacity_a) * (progress - a) / (b - a)
                    rgba = (*pygame.Color(color)[:3], round(opacity * 255))
                    pygame.draw.line(overlay, rgba, (n, 0) if horizontal else (0, n),
                                     (n, rect.h) if horizontal else (rect.w, n))
                    break
        canvas.blit(overlay, rect.topleft)

    def background(self, canvas, screen="menu"):
        if screen not in self.backgrounds:
            result = pygame.Surface(SIZE)
            source = "dungeon-img.png" if screen in ("bag", "talent") else f"{screen}-img.png"
            self.cover(result, source, (0, 0, *SIZE))
            if screen == "credits":
                result.fill(T.BG)
            elif screen in ("bag", "talent"):
                dim = .67 if screen == "bag" else .78
                self.gradient(result, (0, 0, *SIZE), T.BG, [(0, dim), (1, dim)])
                self.gradient(result, (0, 0, *SIZE), T.BG, [(0, .13), (.65, .6), (1, 1)])
            else:
                self.gradient(result, (0, 0, *SIZE), T.BG,
                              [(0, 1), (.28, .961), (.54327 if screen == "menu" else .48, .4), (.68, 0), (1, .133)], True)
            if screen not in ("settings", "bag", "talent"):
                self.gradient(result, (0, 0, *SIZE), "#0c0a0c", [(0, .333), (.28, 0), (.75, 0), (1, .8)])
            elif screen == "settings":
                self.gradient(result, (0, 700, 1920, 380), "#0c0a0c", [(0, 0), (1, .73)])
            self.backgrounds[screen] = result
        canvas.blit(self.backgrounds[screen], (0, 0))

    def panel(self, canvas, rect, border=T.BORDER, fill=T.PANEL):
        rect = pygame.Rect(rect)
        pygame.draw.rect(canvas, fill, rect)
        pygame.draw.rect(canvas, border, rect, 2)

    def button(self, canvas, rect, label, focused=False, enabled=True, size=30):
        rect = pygame.Rect(rect)
        self.panel(canvas, rect, T.GOLD if focused and enabled else T.BORDER,
                   T.HOVER if focused else T.PANEL)
        if focused and enabled:
            pygame.draw.rect(canvas, T.GOLD, (rect.x, rect.y, 3, rect.h))
        self.text(canvas, label, (rect.x + 28, rect.centery - self.font(size).get_height() // 2),
                  size, T.GOLD if focused and enabled else (T.MUTED if enabled else T.DIM))

    def veil(self, canvas, opacity=205):
        layer = pygame.Surface(SIZE, pygame.SRCALPHA)
        layer.fill((10, 8, 10, opacity))
        canvas.blit(layer, (0, 0))

    def header(self, canvas, title, subtitle=""):
        self.background(canvas)
        self.icon(canvas, "menu-img1.svg", (168, 80))
        self.text(canvas, title, (168, 120), 80, pixel=True, spacing=5)
        if subtitle:
            self.text(canvas, subtitle, (172, 245), 24, T.DIM)


class Viewport:
    def __init__(self, window):
        self.window = window
        self.canvas = pygame.Surface(SIZE)
        self.scaled_frame = None

    def bounds(self):
        w, h = self.window.get_size()
        scale = min(w / SIZE[0], h / SIZE[1])
        width, height = max(1, round(SIZE[0] * scale)), max(1, round(SIZE[1] * scale))
        return pygame.Rect((w - width) // 2, (h - height) // 2, width, height)

    def point(self, pos):
        box = self.bounds()
        return ((pos[0] - box.x) * SIZE[0] / box.w, (pos[1] - box.y) * SIZE[1] / box.h)

    def present(self):
        box = self.bounds()
        self.window.fill(T.BG)
        if box.size == SIZE:
            self.window.blit(self.canvas, box.topleft)
        elif box.size == self.window.get_size():
            pygame.transform.scale(self.canvas, box.size, self.window)
        else:
            if self.scaled_frame is None or self.scaled_frame.get_size() != box.size:
                self.scaled_frame = pygame.Surface(box.size).convert(self.window)
            pygame.transform.scale(self.canvas, box.size, self.scaled_frame)
            self.window.blit(self.scaled_frame, box.topleft)
        pygame.display.flip()
