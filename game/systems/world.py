import math
from dataclasses import dataclass

import pygame
from domain.session import identifier


def properties(node):
    return {entry["name"]: entry["value"] for entry in node.get("properties", [])}


@dataclass(frozen=True)
class MapExit:
    rect: pygame.Rect
    target_map: str
    target_spawn: str
    label: str
    requires_flag: str | None = None
    locked_message: str = "這條路目前還不能通行。"
    light: bool = False
    encounter: str | None = None
    guard_position: tuple[int, int] | None = None


class World:
    def __init__(self, data, flags=None):
        flags = flags or {}
        self.tile_width, self.tile_height = data["tilewidth"], data["tileheight"]
        self.width, self.height = data["width"], data["height"]
        if any(type(size) is not int or size <= 0
               for size in (self.tile_width, self.tile_height, self.width, self.height)):
            raise ValueError("地圖或圖塊尺寸無效。")
        self.pixel_size = self.width * self.tile_width, self.height * self.tile_height
        layers = {layer["name"]: layer for layer in data["layers"]}
        collision = layers.get("Collision", {})
        self.collision = collision.get("data")
        self.obstacles = None
        if collision.get("type") == "objectgroup":
            obstacles = [obj for obj in collision["objects"] if not flags.get(obj.get("untilFlag"))]
            walkable = layers.get("Walkable", {}).get("objects")
            self.obstacles = self.build_obstacles(obstacles, walkable)
            self.body_mask = pygame.Mask(self.body((0, 0)).size, fill=True)
        elif not isinstance(self.collision, list) or len(self.collision) != self.width * self.height:
            raise ValueError("地圖缺少有效的碰撞圖層。")
        self.npcs = [npc for npc in layers.get("NPCs", {}).get("objects", [])
                     if not flags.get(npc.get("untilFlag"))]
        self.pickups = layers.get("Pickups", {}).get("objects", [])
        self.encounters = layers.get("Encounters", {}).get("objects", [])
        self.shops = layers.get("Shops", {}).get("objects", [])
        self.overlays = [obj for obj in layers.get("ArtOverlays", {}).get("objects", [])
                         if flags.get(obj["requiresFlag"])]
        self.props = properties(data)
        self.spawns = {obj["name"]: [obj["x"], obj["y"]] for obj in layers.get("Spawns", {}).get("objects", [])}
        self.exits = [self.parse_exit(obj) for obj in layers.get("Exits", {}).get("objects", [])
                      if "availableFlag" not in obj or flags.get(obj["availableFlag"])]

    def build_obstacles(self, objects, walkable):
        solid = pygame.Surface(self.pixel_size, depth=8)
        solid.fill("black" if walkable is None else "white")
        solid.set_colorkey("black")
        for shapes, color in ((walkable or (), "black"), (objects, "white")):
            for obj in shapes:
                x, y = obj["x"], obj["y"]
                if "polygon" in obj:
                    points = [(round(x + point["x"]), round(y + point["y"])) for point in obj["polygon"]]
                    pygame.draw.polygon(solid, color, points)
                else:
                    pygame.draw.rect(solid, color, (x, y, obj["width"], obj["height"]))
        return pygame.mask.from_surface(solid)

    def parse_exit(self, obj):
        props = properties(obj)
        target_map, target_spawn = props.get("targetMap"), props.get("targetSpawn")
        flag, encounter = props.get("requiresFlag"), props.get("encounter")
        guard = None
        if "guardX" in props or "guardY" in props:
            guard = props.get("guardX"), props.get("guardY")
            if (encounter is None or any(type(value) is not int for value in guard)
                    or not pygame.Rect((0, 0), self.pixel_size).collidepoint(guard)):
                raise ValueError("地圖入口的守衛座標無效。")
        rect = pygame.Rect(obj["x"], obj["y"], obj["width"], obj["height"])
        if (not identifier(target_map) or not identifier(target_spawn)
                or (flag is not None and not identifier(flag))
                or (encounter is not None and not identifier(encounter))
                or rect.w <= 0 or rect.h <= 0
                or not pygame.Rect((0, 0), self.pixel_size).contains(rect)):
            raise ValueError("地圖出口的範圍或目的地無效。")
        return MapExit(rect, target_map, target_spawn, obj.get("name", ""), flag,
                       props.get("lockedMessage", "這條路目前還不能通行。"), props.get("light", False), encounter, guard)

    def exit_at(self, position):
        return next((gate for gate in self.exits if gate.rect.collidepoint(position)), None)

    def arrival_at(self, name):
        position = self.spawns.get(name)
        if position is None or not self.walkable(position) or self.exit_at(position):
            raise ValueError("地圖入口的落點無效。")
        return list(position)

    @staticmethod
    def body(position):
        return pygame.Rect(round(position[0] - 10), round(position[1] - 12), 20, 24)

    def walkable(self, position):
        body = self.body(position)
        if not pygame.Rect((0, 0), self.pixel_size).contains(body):
            return False
        if self.obstacles is not None:
            if self.obstacles.overlap(self.body_mask, body.topleft) is not None:
                return False
        else:
            for row in range(body.top // self.tile_height, (body.bottom - 1) // self.tile_height + 1):
                for col in range(body.left // self.tile_width, (body.right - 1) // self.tile_width + 1):
                    if self.collision[row * self.width + col]:
                        return False
        return not any(body.colliderect(pygame.Rect(npc["x"] - 14, npc["y"] - 16, 28, 32)) for npc in self.npcs)

    def move(self, position, dx, dy):
        target = [position[0] + dx, position[1] + dy]
        return target if self.walkable(target) else list(position)

    def nearby(self, position):
        return next((npc for npc in self.npcs if math.dist(position, [npc["x"], npc["y"]]) <= 112), None)
