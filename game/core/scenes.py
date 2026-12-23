class Scene:
    name = "scene"
    transparent = False
    music = None

    def __init__(self, app):
        self.app = app

    def enter(self): pass
    def exit(self): pass
    def handle(self, event): pass
    def update(self, dt): pass
    def render(self, canvas): pass


class SceneStack:
    def __init__(self, app):
        self.app = app
        self.scenes = []

    @property
    def top(self):
        return self.scenes[-1] if self.scenes else None

    def changed(self):
        self.app.input.clear()
        if getattr(self, "has_shown_scene", False):
            self.app.toast_time = 0
        self.has_shown_scene = True
        self.app.notify_scene()

    def push(self, scene):
        self.scenes.append(scene)
        scene.enter()
        self.changed()

    def pop(self):
        if len(self.scenes) > 1:
            self.scenes.pop().exit()
            self.changed()

    def replace(self, scene):
        while self.scenes:
            self.scenes.pop().exit()
        self.push(scene)

    def render(self, canvas):
        first = len(self.scenes) - 1
        while first > 0 and self.scenes[first].transparent:
            first -= 1
        for scene in self.scenes[first:]:
            scene.render(canvas)
