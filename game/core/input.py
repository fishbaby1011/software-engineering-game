import pygame
from domain.settings import FALLBACKS


class Input:
    def __init__(self, settings):
        self.settings = settings
        self.held_keys = set()

    def feed(self, event):
        if event.type == pygame.KEYDOWN:
            self.held_keys.add(pygame.key.name(event.key))
        elif event.type == pygame.KEYUP:
            self.held_keys.discard(pygame.key.name(event.key))

    def clear(self):
        self.held_keys.clear()

    def bindings(self, action):
        return (self.settings.keys[action],) + FALLBACKS.get(action, ())

    def pressed(self, event, action):
        return (event.type == pygame.KEYDOWN and not getattr(event, "repeat", False)
                and pygame.key.name(event.key) in self.bindings(action))

    def held(self, action):
        return bool(self.held_keys.intersection(self.bindings(action)))
