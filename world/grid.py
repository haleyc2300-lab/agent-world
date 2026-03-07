"""
Grid and zone system for Agent World.
Wraps Smallville's 140x100 tile map with zone-based proximity.
Agents are "nearby" if they are in the same sector.
"""
import json
import os
import csv
import random
import numpy as np
from collections import defaultdict

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MATRIX_DIR = os.path.join(
    BASE_DIR, "environment", "frontend_server", "static_dirs",
    "assets", "the_ville", "matrix"
)
VISUALS_DIR = os.path.join(
    BASE_DIR, "environment", "frontend_server", "static_dirs",
    "assets", "the_ville", "visuals"
)


def _read_csv_flat(filepath):
    """Read a CSV file and return list of rows (each row is list of stripped strings)."""
    rows = []
    with open(filepath, "r") as f:
        reader = csv.reader(f)
        for row in reader:
            rows.append([c.strip() for c in row])
    return rows


class Grid:
    """
    Manages the Smallville tile map and provides zone-based proximity.
    """

    def __init__(self):
        meta_path = os.path.join(MATRIX_DIR, "maze_meta_info.json")
        with open(meta_path) as f:
            meta = json.load(f)

        self.maze_width = meta["maze_width"]   # 140
        self.maze_height = meta["maze_height"]  # 100
        self.sq_tile_size = meta["sq_tile_size"]  # 32
        self.world_name = meta["world_name"]  # "the ville"

        # Load block definitions
        blocks_dir = os.path.join(MATRIX_DIR, "special_blocks")

        # Sector blocks: color_code -> sector_name
        sb_rows = _read_csv_flat(os.path.join(blocks_dir, "sector_blocks.csv"))
        self._sector_blocks = {row[0]: row[-1] for row in sb_rows}

        # Arena blocks: color_code -> arena_name
        ab_rows = _read_csv_flat(os.path.join(blocks_dir, "arena_blocks.csv"))
        self._arena_blocks = {row[0]: row[-1] for row in ab_rows}

        # Spawning locations: color_code -> spawn_name
        slb_rows = _read_csv_flat(os.path.join(blocks_dir, "spawning_location_blocks.csv"))
        self._spawn_blocks = {row[0]: row[-1] for row in slb_rows}

        # Load mazes (flat CSV, convert to 2D)
        maze_dir = os.path.join(MATRIX_DIR, "maze")
        collision_raw = _read_csv_flat(os.path.join(maze_dir, "collision_maze.csv"))[0]
        game_object_raw = _read_csv_flat(os.path.join(maze_dir, "game_object_maze.csv"))[0]
        sector_raw = _read_csv_flat(os.path.join(maze_dir, "sector_maze.csv"))[0]
        arena_raw = _read_csv_flat(os.path.join(maze_dir, "arena_maze.csv"))[0]
        spawn_raw = _read_csv_flat(os.path.join(maze_dir, "spawning_location_maze.csv"))[0]

        w = self.maze_width

        self.collision_maze = []
        self._sector_maze = []
        self._arena_maze = []

        # Build tile data and collect zones
        # sectors: sector_name -> set of (x, y) tiles
        self.sectors: dict[str, set[tuple[int, int]]] = defaultdict(set)
        # arenas: "sector:arena" -> set of (x, y) tiles
        self.arenas: dict[str, set[tuple[int, int]]] = defaultdict(set)
        # spawn_points: spawn_label -> (x, y)
        self.spawn_points: dict[str, tuple[int, int]] = {}
        # Reverse lookup: (x, y) -> sector_name
        self.tile_to_sector: dict[tuple[int, int], str] = {}
        # Reverse lookup: (x, y) -> arena_name
        self.tile_to_arena: dict[tuple[int, int], str] = {}

        for i in range(0, len(collision_raw), w):
            row_idx = i // w
            c_row = collision_raw[i:i + w]
            s_row = sector_raw[i:i + w]
            a_row = arena_raw[i:i + w]
            sp_row = spawn_raw[i:i + w]

            go_row = game_object_raw[i:i + w]

            collision_row = []
            for j in range(w):
                x, y = j, row_idx
                # Block tile if collision OR game object (furniture, etc.)
                collision_row.append(c_row[j] != "0" or go_row[j] != "0")

                sector_name = self._sector_blocks.get(s_row[j], "")
                arena_name = self._arena_blocks.get(a_row[j], "")

                if sector_name:
                    self.sectors[sector_name].add((x, y))
                    self.tile_to_sector[(x, y)] = sector_name

                if arena_name and sector_name:
                    arena_key = f"{sector_name}:{arena_name}"
                    self.arenas[arena_key].add((x, y))
                    self.tile_to_arena[(x, y)] = arena_key

                spawn_label = self._spawn_blocks.get(sp_row[j], "")
                if spawn_label and (x, y) not in self.spawn_points.values():
                    self.spawn_points[spawn_label] = (x, y)

            self.collision_maze.append(collision_row)

        # Also block tiles from Tiled map visual layers (furniture, walls, foreground)
        self._apply_visual_layer_blocking()

        # Build list of sector names for easy access
        self.sector_names = sorted(self.sectors.keys())

        # Pre-compute walkable tiles per sector for spawning
        self._walkable_sector_tiles: dict[str, list[tuple[int, int]]] = {}
        for sector, tiles in self.sectors.items():
            walkable = [(x, y) for (x, y) in tiles if not self.collision_maze[y][x]]
            if walkable:
                self._walkable_sector_tiles[sector] = walkable

    def _apply_visual_layer_blocking(self):
        """Block tiles that have visual objects from the Tiled map JSON."""
        map_path = os.path.join(VISUALS_DIR, "the_ville_jan7.json")
        if not os.path.exists(map_path):
            return
        with open(map_path) as f:
            tiled = json.load(f)
        block_layers = {
            "Wall", "Interior Furniture L1", "Interior Furniture L2 ",
            "Foreground L1", "Foreground L2",
            "Exterior Decoration L1", "Exterior Decoration L2",
        }
        w = self.maze_width
        for layer in tiled.get("layers", []):
            if layer.get("name") not in block_layers:
                continue
            tiles = layer.get("data", [])
            for i, tile_id in enumerate(tiles):
                if tile_id != 0:
                    x, y = i % w, i // w
                    if 0 <= y < self.maze_height:
                        self.collision_maze[y][x] = True

    def get_sector(self, x: int, y: int) -> str:
        """Get sector name for a tile position."""
        return self.tile_to_sector.get((x, y), "")

    def get_arena(self, x: int, y: int) -> str:
        """Get arena key (sector:arena) for a tile position."""
        return self.tile_to_arena.get((x, y), "")

    def is_walkable(self, x: int, y: int) -> bool:
        """Return True if the tile at (x, y) is within bounds and not blocked."""
        if x < 0 or x >= self.maze_width or y < 0 or y >= self.maze_height:
            return False
        return not self.collision_maze[y][x]

    def find_nearest_walkable(self, x: int, y: int, max_radius: int = 10) -> tuple[int, int] | None:
        """Find the nearest walkable tile to (x, y) using BFS outward."""
        if self.is_walkable(x, y):
            return (x, y)
        from collections import deque
        visited = set()
        queue = deque([(x, y)])
        visited.add((x, y))
        while queue:
            cx, cy = queue.popleft()
            for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in visited:
                    continue
                if abs(nx - x) > max_radius or abs(ny - y) > max_radius:
                    continue
                visited.add((nx, ny))
                if self.is_walkable(nx, ny):
                    return (nx, ny)
                queue.append((nx, ny))
        return None

    def are_nearby(self, x1: int, y1: int, x2: int, y2: int) -> bool:
        """Two positions are nearby if in the same sector."""
        s1 = self.get_sector(x1, y1)
        s2 = self.get_sector(x2, y2)
        return s1 != "" and s1 == s2

    def get_random_spawn_position(self) -> tuple[int, int]:
        """Get a random walkable position from any sector."""
        all_walkable = []
        for tiles in self._walkable_sector_tiles.values():
            all_walkable.extend(tiles)
        if all_walkable:
            return random.choice(all_walkable)
        return (70, 50)  # fallback center

    def get_random_position_in_sector(self, sector_name: str) -> tuple[int, int]:
        """Get a random walkable tile in a given sector."""
        tiles = self._walkable_sector_tiles.get(sector_name, [])
        if tiles:
            return random.choice(tiles)
        return self.get_random_spawn_position()

    def find_path(self, start: tuple[int, int], end: tuple[int, int]) -> list[tuple[int, int]]:
        """
        BFS pathfinding adapted from Smallville's path_finder_v2.
        Returns list of (x, y) coordinates from start to end.
        """
        sx, sy = start
        ex, ey = end

        if sx == ex and sy == ey:
            return [start]

        # Build collision grid (1 = blocked, 0 = open)
        h = self.maze_height
        w = self.maze_width

        # BFS distance matrix
        m = [[0] * w for _ in range(h)]
        m[sy][sx] = 1

        k = 0
        max_steps = 300
        while m[ey][ex] == 0 and k < max_steps:
            k += 1
            for i in range(h):
                for j in range(w):
                    if m[i][j] == k:
                        for di, dj in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                            ni, nj = i + di, j + dj
                            if 0 <= ni < h and 0 <= nj < w:
                                if m[ni][nj] == 0 and not self.collision_maze[ni][nj]:
                                    m[ni][nj] = k + 1

        if m[ey][ex] == 0:
            return [start]  # no path found

        # Trace back
        i, j = ey, ex
        k = m[i][j]
        path = [(j, i)]  # (x, y)
        while k > 1:
            for di, dj in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                ni, nj = i + di, j + dj
                if 0 <= ni < h and 0 <= nj < w and m[ni][nj] == k - 1:
                    i, j = ni, nj
                    path.append((j, i))
                    k -= 1
                    break
            else:
                break

        path.reverse()
        return path

    def get_sector_center(self, sector_name: str) -> tuple[int, int] | None:
        """Get the approximate center of a sector."""
        tiles = self.sectors.get(sector_name, set())
        if not tiles:
            return None
        xs = [t[0] for t in tiles]
        ys = [t[1] for t in tiles]
        return (sum(xs) // len(xs), sum(ys) // len(ys))
