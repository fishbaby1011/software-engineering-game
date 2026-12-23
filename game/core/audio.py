import json

import pygame


# Filename, volume slider, and relative mix level for each event.
EFFECTS = {
    "ui": ("typing.ogg", "effects", .42),
    "typing": ("typing.ogg", "effects", .38),
    "step": ("step.ogg", "ambient", .53),
    "grass": ("grass.ogg", "ambient", .55),
    "door": ("door.ogg", "effects", .85),
    "pickup": ("pickup.ogg", "effects", .8),
    "attack": ("attack.ogg", "effects", .87),
    "heavy": ("heavy.ogg", "effects", .9),
    "spear": ("spear.ogg", "effects", .86),
    "hurt": ("hurt.ogg", "effects", .84),
    "death": ("death.ogg", "effects", .9),
    "bell": ("bell.ogg", "effects", .8),
}
FOOTSTEPS = {"step", "grass"}


class Audio:
    def __init__(self, settings, assets, web=None):
        self.settings = settings
        self.directory = assets / "audio"
        self.web = web
        self.sounds = {}
        self.track = None
        self.enabled = False
        self.footstep_channel = None

    def enable(self):
        if self.enabled:
            return
        if self.web is not None:
            self.web.enable()
            self.web.preload(json.dumps(sorted({effect[0] for effect in EFFECTS.values()})))
            self.enabled = True
            self.refresh_volume()
            self.play_music()
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(44100, -16, 2, 512)
        except pygame.error:
            return
        pygame.mixer.set_reserved(1)
        self.footstep_channel = pygame.mixer.Channel(0)
        self.enabled = True
        self.play_music()

    def volume(self, category):
        volumes = self.settings.volumes
        master = volumes["master"] / 100
        return master if category == "master" else master * volumes[category] / 100

    def refresh_volume(self):
        if not self.enabled:
            return
        if self.web is not None:
            volumes = self.settings.volumes
            self.web.setLevels(volumes["master"] / 100, volumes["music"] / 100,
                               volumes["effects"] / 100, volumes["ambient"] / 100)
            return
        pygame.mixer.music.set_volume(self.volume("music"))
        for name, sound in self.sounds.items():
            if sound is not None:
                _, category, gain = EFFECTS[name]
                sound.set_volume(self.volume(category) * gain)

    def set_music(self, track):
        if track != self.track:
            self.track = track
            if self.enabled:
                self.play_music()

    def play_music(self):
        if self.web is not None:
            self.web.setMusic(self.track or "")
            return
        music = pygame.mixer.music
        music.stop()
        if self.track is None:
            music.unload()
            return
        try:
            music.load(str(self.directory / f"{self.track}.ogg"))
            music.set_volume(self.volume("music"))
            music.play(-1)
        except (OSError, pygame.error) as error:
            print(f"Game music could not play ({self.track}): {error}")

    def play(self, name):
        if not self.enabled:
            return
        filename, category, gain = EFFECTS[name]
        volume = self.volume(category) * gain
        if not volume:
            return
        footstep = name in FOOTSTEPS
        if self.web is not None:
            group = "footstep" if footstep else ""
            self.web.play(name, filename, category, gain, group)
            return
        channel = self.footstep_channel if footstep else None
        if channel is not None and channel.get_busy():
            return
        if name not in self.sounds:
            try:
                self.sounds[name] = pygame.mixer.Sound(str(self.directory / filename))
            except (OSError, pygame.error) as error:
                self.sounds[name] = None
                print(f"Game sound could not load ({filename}): {error}")
        sound = self.sounds[name]
        if sound is not None:
            sound.set_volume(volume)
            if channel is not None:
                channel.play(sound)
            else:
                sound.play()

    def stop(self, name):
        if self.web is not None:
            self.web.stop(name)
            return
        sound = self.sounds.get(name)
        if sound is not None:
            sound.fadeout(35)
