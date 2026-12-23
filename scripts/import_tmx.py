"""Inspect a Tiled map and stage its art and gameplay data for the game."""
import argparse
from bisect import bisect_right
from collections import Counter
from contextlib import nullcontext
from dataclasses import dataclass
from io import BytesIO
import json
import math
from pathlib import Path, PurePosixPath
import posixpath
import re
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[1]
DIMENSIONS = ("width", "height", "tilewidth", "tileheight")
OBJECT_LAYERS = ("Spawns", "Exits", "NPCs")
GID_MASK = 0x0FFFFFFF
FLIP_HORIZONTAL = 0x80000000
FLIP_VERTICAL = 0x40000000
FLIP_DIAGONAL = 0x20000000


class MapFiles:
    def __init__(self, source, archive):
        self.folder = source.parent
        self.archive = archive
        self.entry = source.name
        if archive is not None:
            maps = [name for name in archive.namelist()
                    if name.lower().endswith(".tmx") and "__MACOSX" not in PurePosixPath(name).parts]
            if len(maps) != 1:
                raise ValueError("ZIP 內須有一份 .tmx 地圖。")
            self.entry = self.relative("", maps[0])

    def relative(self, document, reference):
        reference = reference.replace("\\", "/")
        if reference.startswith("/") or ":" in reference.split("/")[0]:
            raise ValueError(f"請在 Tiled 使用相對素材路徑：{reference}")
        path = posixpath.normpath(posixpath.join(posixpath.dirname(document), reference))
        if self.archive is not None and (path == ".." or path.startswith("../")):
            raise ValueError(f"相依檔案位於 ZIP 外：{path}")
        return path

    def exists(self, path):
        if self.archive is None:
            return (self.folder / path).is_file()
        try:
            return not self.archive.getinfo(path).is_dir()
        except KeyError:
            return False

    def read(self, path):
        if self.archive is None:
            return (self.folder / path).read_bytes()
        return self.archive.read(path)


@dataclass
class TileLayer:
    node: ElementTree.Element
    data: list[int]

    @property
    def name(self):
        return self.node.get("name", "")


def read_tile_layer(node, width, height):
    data = node.find("data")
    if data is None or data.get("compression") or data.find("chunk") is not None:
        raise ValueError(f"請在 Tiled 將「{node.get('name')}」改為有限地圖的 CSV 圖層。")
    if data.get("encoding") == "csv":
        values = [int(value) for value in (data.text or "").strip().rstrip(",").split(",") if value.strip()]
    elif data.get("encoding") is None:
        values = [int(tile.attrib["gid"]) for tile in data.findall("tile")]
    else:
        raise ValueError(f"請在 Tiled 將「{node.get('name')}」儲存為 CSV 圖層。")

    if ((int(node.attrib["width"]), int(node.attrib["height"])) != (width, height)
            or len(values) != width * height or any(not 0 <= value <= 0xFFFFFFFF for value in values)):
        raise ValueError(f"「{node.get('name')}」的圖塊數量或 GID 無效。")
    return TileLayer(node, values)


@dataclass
class Tileset:
    node: ElementTree.Element
    image: ElementTree.Element
    path: str

    def tile(self, atlas, index, gid):
        width, height = int(self.node.attrib["tilewidth"]), int(self.node.attrib["tileheight"])
        column_count = int(self.node.attrib["columns"])
        spacing, margin = int(self.node.get("spacing", "0")), int(self.node.get("margin", "0"))
        row, column = divmod(index, column_count)
        source = (margin + column * (width + spacing), margin + row * (height + spacing), width, height)
        tilecount = self.node.get("tilecount")
        if (tilecount is not None and index >= int(tilecount)) or not atlas.get_rect().contains(source):
            raise ValueError(f"圖塊 {gid & GID_MASK} 超出圖集範圍：{self.path}")

        import pygame

        tile = atlas.subsurface(source)
        if gid & FLIP_DIAGONAL:
            tile = pygame.transform.flip(pygame.transform.rotate(tile, -90), True, False)
        if gid & (FLIP_HORIZONTAL | FLIP_VERTICAL):
            tile = pygame.transform.flip(tile, bool(gid & FLIP_HORIZONTAL), bool(gid & FLIP_VERTICAL))
        return tile


def find_tilesets(files, root, gids):
    refs = {int(node.attrib["firstgid"]): node for node in root.findall("tileset")}
    starts = sorted(refs)
    usage = Counter()
    resolved = {}
    missing = set()
    for gid, count in gids.items():
        index = bisect_right(starts, gid) - 1
        if index < 0:
            raise ValueError(f"圖塊 {gid} 沒有對應的圖集。")
        usage[starts[index]] += count

    for first in sorted(usage):
        node, document = refs[first], files.entry
        if "source" in node.attrib:
            document = files.relative(document, node.attrib["source"])
            if not files.exists(document):
                missing.add(document)
                continue
            node = ElementTree.fromstring(files.read(document))
        image = node.find("image")
        if image is None or "source" not in image.attrib or int(node.get("columns", "0")) <= 0:
            raise ValueError(f"圖集「{node.get('name')}」需要使用一張外部圖集圖片。")
        path = files.relative(document, image.attrib["source"])
        if not files.exists(path):
            missing.add(path)
        resolved[first] = Tileset(node, image, path)

    print(f"圖面使用 {len(usage)} 組圖集")
    for first, tileset in resolved.items():
        print(f"  {tileset.path}（{usage[first]} 格）")
    return starts, resolved, sorted(missing)


def rendered_art(files, root, size, layers, starts, tilesets):
    import pygame

    width, height, tile_width, tile_height = size
    surface = pygame.Surface((width * tile_width, height * tile_height), pygame.SRCALPHA)
    background = root.get("backgroundcolor")
    if background:
        surface.fill(background if len(background) == 7 else "#" + background[3:] + background[1:3])
    atlases = {}
    for first, tileset in tilesets.items():
        image = tileset.image
        atlas = pygame.image.load(BytesIO(files.read(tileset.path)), tileset.path)
        if any(key in image.attrib and int(image.attrib[key]) != length
               for key, length in zip(("width", "height"), atlas.get_size())):
            raise ValueError(f"圖集尺寸與 TMX 記錄不符：{tileset.path}")
        if "trans" in image.attrib:
            atlas.set_colorkey("#" + image.attrib["trans"].lstrip("#"))
        atlases[first] = atlas

    cached_tiles = {}
    render_order = root.get("renderorder", "right-down")
    columns = range(width - 1, -1, -1) if render_order.startswith("left-") else range(width)
    rows = range(height - 1, -1, -1) if render_order.endswith("-up") else range(height)
    for layer in layers:
        node = layer.node
        if "tintcolor" in node.attrib or any(float(node.get(axis, "1")) != 1 for axis in ("parallaxx", "parallaxy")):
            raise ValueError(f"「{layer.name}」的色調或視差無法轉成靜態底圖。")
        opacity = float(node.get("opacity", "1"))
        target = surface if opacity == 1 else pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        offset_x, offset_y = (round(float(node.get(axis, "0"))) for axis in ("offsetx", "offsety"))
        for y in rows:
            for x in columns:
                gid = layer.data[y * width + x]
                tile_id = gid & GID_MASK
                if not tile_id:
                    continue
                if gid not in cached_tiles:
                    first = starts[bisect_right(starts, tile_id) - 1]
                    tileset = tilesets[first]
                    tile = tileset.tile(atlases[first], tile_id - first, gid)
                    offset = tileset.node.find("tileoffset")
                    cached_tiles[gid] = (tile, int(offset.get("x", "0")) if offset is not None else 0,
                                         int(offset.get("y", "0")) if offset is not None else 0)
                tile, tile_x, tile_y = cached_tiles[gid]
                target.blit(tile, (x * tile_width + offset_x + tile_x,
                                   (y + 1) * tile_height - tile.get_height() + offset_y + tile_y))
        if target is not surface:
            target.set_alpha(round(opacity * 255))
            surface.blit(target, (0, 0))
    return surface


def properties(node):
    values = {}
    for prop in node.findall("properties/property"):
        value = prop.get("value", prop.text or "")
        kind = prop.get("type", "string")
        if kind in ("int", "object"):
            value = int(value or "0")
        elif kind == "float":
            value = float(value or "0")
        elif kind == "bool":
            value = value == "true"
        elif kind == "class":
            raise ValueError(f"遊戲屬性不支援 class：{prop.attrib['name']}")
        values[prop.attrib["name"]] = value
    return values


def property_list(values):
    return [{"name": name, "value": value} for name, value in values.items()]


def collision_objects(group):
    objects = []
    dx, dy = (float(group.get(axis, "0")) for axis in ("offsetx", "offsety"))
    for obj in group.findall("object"):
        if ("gid" in obj.attrib or "template" in obj.attrib or float(obj.get("rotation", "0"))
                or any(child.tag not in ("properties", "polygon") for child in obj)):
            raise ValueError("Collision 物件須為未旋轉的矩形或多邊形。")
        shape = {key: float(obj.get(key, "0")) for key in ("x", "y", "width", "height")}
        shape.update(name=obj.get("name", ""), x=shape["x"] + dx, y=shape["y"] + dy)
        if (polygon := obj.find("polygon")) is not None:
            points = [tuple(map(float, pair.split(","))) for pair in polygon.attrib["points"].split()]
            if len(points) < 3 or any(len(point) != 2 or not all(map(math.isfinite, point)) for point in points):
                raise ValueError("Collision 多邊形座標無效。")
            shape["polygon"] = [{"x": x, "y": y} for x, y in points]
        elif shape["width"] < 0 or shape["height"] < 0:
            raise ValueError("Collision 矩形的寬高不可為負值。")
        elif shape["width"] == 0 or shape["height"] == 0:
            continue
        if not all(math.isfinite(shape[key]) for key in ("x", "y", "width", "height")):
            raise ValueError("Collision 物件座標無效。")
        objects.append(shape)
    return objects


def game_data(root, size, collision, map_id):
    if collision is None:
        raise ValueError("這份地圖沒有 Collision 圖層。可用 --render-only 先輸出原始地圖圖面。")
    sys.path.insert(0, str(ROOT / "game"))
    from domain.session import identifier
    from systems.world import World

    if isinstance(collision, TileLayer):
        layers = [{"name": "Collision", "type": "tilelayer",
                   "data": [int(bool(value & GID_MASK)) for value in collision.data]}]
    else:
        layers = [{"name": "Collision", "type": "objectgroup", "objects": collision_objects(collision)}]
    for group in root.findall("objectgroup"):
        name = group.get("name")
        if name not in OBJECT_LAYERS:
            continue
        dx, dy = (float(group.get(axis, "0")) for axis in ("offsetx", "offsety"))
        objects = []
        for obj in group.findall("object"):
            point = obj.find("point") is not None
            if any(child.tag not in ("properties", "point") for child in obj):
                raise ValueError(f"「{name}」需要使用點或矩形物件。")
            if "gid" in obj.attrib or "template" in obj.attrib or float(obj.get("rotation", "0")):
                raise ValueError(f"「{name}」有無法匯入的旋轉或圖塊物件。")
            label = obj.get("name", "")
            if name == "Spawns" and not identifier(label):
                raise ValueError(f"入口名稱無效：{label}")
            if name == "Exits" and point:
                raise ValueError("出口必須是有寬高的矩形。")
            xywh = {key: float(obj.get(key, "0")) for key in ("x", "y", "width", "height")}
            xywh["x"] += dx
            xywh["y"] += dy
            if not all(math.isfinite(value) for value in xywh.values()):
                raise ValueError(f"物件座標無效：{label}")
            objects.append({"name": label, **xywh, "properties": property_list(properties(obj))})
        if name == "Spawns" and len({obj["name"] for obj in objects}) != len(objects):
            raise ValueError("入口名稱不可重複。")
        if any(layer["name"] == name for layer in layers):
            raise ValueError(f"有多個同名的遊戲圖層：{name}")
        layers.append({"name": name, "type": "objectgroup", "objects": objects})

    data = dict(zip(DIMENSIONS, size))
    data.update(type="map", orientation="orthogonal", layers=layers,
                properties=property_list({**properties(root), "art": map_id}))
    world = World(data)
    for name in world.spawns:
        world.arrival_at(name)
    return data


def import_map(files, args):
    root = ElementTree.fromstring(files.read(files.entry))
    if root.tag != "map" or root.get("orientation") != "orthogonal" or root.get("infinite", "0") != "0":
        raise ValueError("目前可匯入有限範圍的正交 Tiled 地圖。")
    size = tuple(int(root.attrib[key]) for key in DIMENSIONS)
    width, height, tile_width, tile_height = size
    if min(size) <= 0:
        raise ValueError("地圖或圖塊尺寸無效。")
    if root.find("group") is not None or root.find("imagelayer") is not None:
        raise ValueError("目前可匯入獨立的圖塊層與遊戲物件層。")
    layers = [read_tile_layer(node, width, height) for node in root.findall("layer")]
    collision_tiles = [layer for layer in layers if layer.name.casefold() == "collision"]
    collision_groups = [node for node in root.findall("objectgroup") if node.get("name", "").casefold() == "collision"]
    if len(collision_tiles) + len(collision_groups) > 1:
        raise ValueError("有多個 Collision 圖層。")
    if collision_tiles and any(float(collision_tiles[0].node.get(axis, "0")) for axis in ("offsetx", "offsety")):
        raise ValueError("Collision 圖層須與地圖格線對齊。")
    collision = collision_tiles + collision_groups
    art_layers = [layer for layer in layers if layer.name.casefold() != "collision" and layer.node.get("visible", "1") == "1"]
    counts = Counter(gid & GID_MASK for layer in art_layers for gid in layer.data if gid & GID_MASK)

    print(f"{files.entry}｜{width}×{height} 格｜每格 {tile_width}×{tile_height} 像素")
    print("圖塊層：" + "、".join(layer.name for layer in layers))
    print("碰撞層：" + ("有" if collision else "缺少 Collision"))
    starts, tilesets, missing = find_tilesets(files, root, counts)
    if missing:
        raise ValueError("缺少相依檔案：\n  " + "\n  ".join(missing))
    if args.check:
        print("圖面相依檔案齊全。")
        return

    data = None if args.render_only else game_data(root, size, next(iter(collision), None), args.map_id)
    art = rendered_art(files, root, size, art_layers, starts, tilesets)
    suffix = "-preview" if args.render_only else ""
    destination = args.output or ROOT / "artifacts" / "tmx-import" / (args.map_id + suffix)
    if destination.exists():
        raise ValueError(f"輸出目錄已存在，請透過 --output 選擇新目錄：{destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    import pygame

    with TemporaryDirectory(dir=destination.parent) as staging:
        folder = Path(staging) / "map"
        folder.mkdir()
        pygame.image.save(art, folder / f"{args.map_id}.png")
        if data is not None:
            (folder / f"{args.map_id}.json").write_text(
                json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        folder.rename(destination)
    print(f"已輸出到 {destination}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Tiled .tmx 或包含一份地圖的 .zip")
    parser.add_argument("--map-id", help="輸出所用的遊戲地圖 ID")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="列出圖層和相依素材")
    mode.add_argument("--render-only", action="store_true", help="先輸出地圖 PNG")
    parser.add_argument("--output", type=Path, help="指定新的輸出目錄")
    args = parser.parse_args()
    if not args.check and not (args.map_id and re.fullmatch(r"[a-z0-9_]{1,64}", args.map_id)):
        parser.error("輸出需指定 --map-id，使用小寫英文字母、數字或底線。")
    if args.source.suffix.lower() not in (".tmx", ".zip"):
        parser.error("來源需為 .tmx 或 .zip。")
    try:
        with ZipFile(args.source) if args.source.suffix.lower() == ".zip" else nullcontext() as archive:
            import_map(MapFiles(args.source, archive), args)
    except (BadZipFile, ElementTree.ParseError, OSError, KeyError, ValueError, RuntimeError) as error:
        sys.stdout.flush()
        print(f"TMX 匯入停止。{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
