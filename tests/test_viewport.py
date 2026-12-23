import pygame
from ui.painter import Viewport, SIZE


def test_downscaling_does_not_blend_pixel_edges():
    pygame.display.init()
    display = pygame.display.set_mode((85, 48))
    viewport = Viewport(display)
    viewport.canvas.fill("black")
    pygame.draw.rect(viewport.canvas, "white", (0, 0, 960, 1080))
    viewport.present()
    # A black/white edge at a non-integer scale must not gain gray pixels.
    colors = {tuple(display.get_at((x, 24)))[:3] for x in range(85)}
    assert colors == {(0, 0, 0), (255, 255, 255)}


def test_native_render_preserves_pixels_and_input_coordinates():
    pygame.display.init()
    display = pygame.display.set_mode(SIZE)
    viewport = Viewport(display)
    viewport.canvas.fill("black")
    viewport.canvas.set_at((100, 50), "white")
    viewport.present()
    assert display.get_at((100, 50)) == pygame.Color("white")
    assert display.get_at((101, 50)) == pygame.Color("black")
    assert viewport.point((100, 50)) == (100, 50)
