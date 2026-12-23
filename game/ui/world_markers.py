from functools import lru_cache

import pygame

INK = "#181319"
COLORS = {
    "portal": "#a3fbff",
    "exit": "#ffe2a6",
    "locked": "#d4c4ac",
    "pickup": "#fff1a8",
    "encounter": "#ffd3ae",
    "shop": "#f2c475",
}
LIGHT = {
    "portal": (59, 212, 255),
    "exit": (250, 180, 82),
    "pickup": (255, 187, 60),
    "encounter": (245, 137, 78),
}


@lru_cache(maxsize=len(LIGHT))
def ground_glow(kind):
    glow = pygame.Surface((192, 86), pygame.SRCALPHA)
    center = glow.get_rect().center
    for radius in range(12, 0, -1):
        area = pygame.Rect(0, 0, radius * 16, radius * 7)
        area.center = center
        pygame.draw.ellipse(glow, (*LIGHT[kind], 100 - 8 * radius), area)
    return glow


@lru_cache(maxsize=4)
def star_frame(atlas, bright, size):
    frame = atlas.subsurface((32 * int(bright), 0, 32, 32))
    return pygame.transform.scale(frame, (size, size))


def draw_marker(paint, canvas, point, kind, pulse, bright, traveler, occupied=False):
    """Draw a marker and return the lowest line for its label. Someone standing on it hides the icon."""
    x, y = point
    color = COLORS[kind]
    if kind in LIGHT:
        glow = ground_glow(kind)
        canvas.blit(glow, glow.get_rect(center=point))
        width = (114 if kind == "portal" else 92) + round(12 * pulse)
        ground = pygame.Rect(0, 0, width, width * 3 // 8)
        ground.center = point
        pygame.draw.ellipse(canvas, INK, ground, 7)
        pygame.draw.ellipse(canvas, color, ground.inflate(-4, -4), 3)

    if kind == "portal":
        opening = pygame.Rect(x - 42, y - 111, 84, 115)
        pygame.draw.ellipse(canvas, INK, opening.inflate(8, 8))
        pygame.draw.ellipse(canvas, "#214252", opening)
        pygame.draw.ellipse(canvas, "#56cce5", opening, 5)
        pygame.draw.ellipse(canvas, color, opening.inflate(-12, -13), 3)
        star = star_frame(paint.image("royal-light.png", "world"), bright, 96)
        canvas.blit(star, star.get_rect(center=(x, y - 54)))
        return y - 124

    if occupied:
        return y

    lift = round(8 * pulse)
    if kind == "pickup":
        cy = y - 53 - lift
        badge = pygame.Rect(x - 41, cy - 41, 82, 82)
        if traveler and badge.colliderect(traveler):
            cy = traveler.top - 47
        pygame.draw.circle(canvas, INK, (x, cy), 41)
        pygame.draw.circle(canvas, color, (x, cy), 41, 2)
        star = star_frame(paint.image("relic-star.png", "world"), bright, 128)
        canvas.blit(star, star.get_rect(center=(x, cy)))
        return cy - 48

    cy = y - 44 - lift
    badge = pygame.Rect(x - 23, cy - 23, 46, 46)
    pygame.draw.ellipse(canvas, INK, badge)
    pygame.draw.ellipse(canvas, color, badge, 3)
    if kind == "locked":
        pygame.draw.rect(canvas, color, (x - 8, cy - 1, 16, 12), border_radius=2)
        pygame.draw.rect(canvas, color, (x - 5, cy - 9, 10, 12), 2, border_radius=5)
    elif kind == "encounter":
        pygame.draw.line(canvas, color, (x, cy - 11), (x, cy + 1), 4)
        pygame.draw.circle(canvas, color, (x, cy + 9), 2)
    elif kind == "shop":
        pygame.draw.arc(canvas, color, (x - 6, cy - 12, 12, 15), 0, 3.15, 2)
        pygame.draw.rect(canvas, color, (x - 10, cy - 4, 20, 15), 2, border_radius=2)
    else:
        pygame.draw.lines(canvas, color, False, ((x - 10, cy - 3), (x, cy + 7), (x + 10, cy - 3)), 3)
    return badge.top - 10


def draw_label(paint, canvas, area, point, kind, name, hint, traveler):
    x, bottom = point
    color = COLORS[kind]
    title = paint.text_image(name, 26, color, weight="medium")
    action = paint.text_image(hint, 21, "#f8eee0", weight="medium") if hint else None
    width = max(title.get_width(), action.get_width() if action else 0) + 30
    height = title.get_height() + (action.get_height() if action else 0) + 14
    box = pygame.Rect(x - width // 2, bottom - height, width, height)
    bounds = area.inflate(-18, -16)
    box.clamp_ip(bounds)
    if box.colliderect(traveler):
        box.x = traveler.right + 12 if traveler.centerx < bounds.centerx else traveler.left - width - 12
        box.clamp_ip(bounds)
    canvas.fill(INK, box)
    pygame.draw.rect(canvas, color, box, 2, border_radius=4)
    canvas.blit(title, title.get_rect(midtop=(box.centerx, box.y + 6)))
    if action:
        canvas.blit(action, action.get_rect(midtop=(box.centerx, box.y + 6 + title.get_height())))
