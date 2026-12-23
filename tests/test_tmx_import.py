from io import BytesIO
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pygame

from services.content import ContentRepository
from systems.world import World


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "import_tmx.py"


def run_import(source, *args):
    return subprocess.run([sys.executable, str(SCRIPT), str(source), *map(str, args)],
                          capture_output=True, text=True, check=False)


def map_package(path, include_shop=True, include_collision=True):
    road = pygame.Surface((32, 32))
    road.fill("red")
    road.fill("green", (0, 16, 16, 16))
    road.fill("blue", (16, 0, 16, 16))
    shop = pygame.Surface((32, 32), pygame.SRCALPHA)
    shop.fill("yellow", (12, 12, 8, 8))

    collision = """
      <layer name="Collision" width="3" height="2" visible="0">
        <data encoding="csv">0,0,3,0,0,0</data>
      </layer>
    """ if include_collision else ""
    with ZipFile(path, "w") as archive:
        archive.writestr("maps/冒險.tmx", f"""
          <map orientation="orthogonal" width="3" height="2" tilewidth="32" tileheight="32">
            <tileset firstgid="1" source="../tiles/road.tsx"/>
            <tileset firstgid="2" name="shop" tilewidth="32" tileheight="32" columns="1" tilecount="1">
              <image source="../tiles/商店.png" width="32" height="32"/>
            </tileset>
            <tileset firstgid="3" source="../tiles/annotation.tsx"/>
            <layer name="底圖" width="3" height="2">
              <data encoding="csv">1,536870913,1,1,1,1</data>
            </layer>
            <layer name="商店" width="3" height="2">
              <data encoding="csv">0,0,0,0,0,2</data>
            </layer>
            {collision}
            <properties><property name="title" value="冒險區域"/></properties>
            <objectgroup name="Spawns" offsety="2">
              <object name="entry" x="16" y="46"><point/></object>
            </objectgroup>
            <objectgroup name="Exits">
              <object name="回要塞" x="32" y="32" width="32" height="32">
                <properties>
                  <property name="targetMap" value="fortress_start"/>
                  <property name="targetSpawn" value="from_city"/>
                </properties>
              </object>
            </objectgroup>
            <objectgroup name="NPCs">
              <object name="商人" x="80" y="48"><point/></object>
            </objectgroup>
          </map>
        """)
        archive.writestr("tiles/road.tsx", """
          <tileset name="road" tilewidth="32" tileheight="32" columns="1" tilecount="1">
            <image source="road.png" width="32" height="32"/>
          </tileset>
        """)
        files = {"road.png": road}
        if include_shop:
            files["商店.png"] = shop
        for filename, surface in files.items():
            buffer = BytesIO()
            pygame.image.save(surface, buffer, filename)
            archive.writestr(f"tiles/{filename}", buffer.getvalue())
    return path


def test_import_zip_renders_layers_and_loads_through_game(tmp_path):
    package = map_package(tmp_path / "adventure.zip")
    output = tmp_path / "maps"
    (tmp_path / "dialogues.json").write_text("{}", encoding="utf-8")

    result = run_import(package, "--map-id", "adventure", "--output", output)
    assert result.returncode == 0, result.stderr
    art = pygame.image.load(output / "adventure.png")
    assert art.get_size() == (96, 64)
    assert art.get_at((56, 8)) == pygame.Color("green")
    assert art.get_at((80, 48)) == pygame.Color("yellow")
    assert art.get_at((68, 36)) == pygame.Color("red")

    data = ContentRepository(tmp_path).load_map("adventure")
    world = World(data)
    assert world.props["title"] == "冒險區域"
    assert world.props["art"] == "adventure"
    assert world.arrival_at("entry") == [16, 48]
    assert not world.walkable([80, 16])
    assert world.exit_at([48, 48]).target_spawn == "from_city"
    assert world.npcs[0]["name"] == "商人"


def test_report_missing_art_without_staging_replacement(tmp_path):
    package = map_package(tmp_path / "adventure.zip", include_shop=False)
    result = run_import(package, "--check")
    assert result.returncode == 1
    assert "3×2 格" in result.stdout
    assert "tiles/商店.png" in result.stderr
    assert "annotation.tsx" not in result.stderr

    output = tmp_path / "maps"
    result = run_import(package, "--map-id", "adventure", "--output", output)
    assert result.returncode == 1
    assert not output.exists()


def test_map_without_collision_can_still_export_art(tmp_path):
    package = map_package(tmp_path / "adventure.zip", include_collision=False)
    output = tmp_path / "maps"
    args = ("--map-id", "adventure", "--output", output)
    result = run_import(package, *args)
    assert result.returncode == 1
    assert "Collision" in result.stderr
    assert not output.exists()

    result = run_import(package, *args, "--render-only")
    assert result.returncode == 0, result.stderr
    assert list(output.iterdir()) == [output / "adventure.png"]
