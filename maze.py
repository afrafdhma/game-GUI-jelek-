"""Game 2: Crystal Maze dengan robot pemain, 3 drone ber-AI berbeda, perisai, dan 3 level."""

from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass, field
from typing import Callable

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPolygonF

from effects import (
    AMBER,
    CRIMSON,
    CYAN,
    EMERALD,
    LOGICAL_HEIGHT,
    LOGICAL_WIDTH,
    MAGENTA,
    TEXT_MUTED,
    TEXT_PRIMARY,
    VIOLET,
    FloatingTextSystem,
    ParticleSystem,
    SoundEngine,
    color_with_alpha,
    draw_background,
    draw_glow_circle,
    draw_glow_rect,
    draw_hud_chip,
    draw_overlay_panel,
    lerp,
    make_font,
)
from storage import Storage

Coord = tuple[int, int]

TILE_SIZE = 44
MAZE_COLS = 21
MAZE_ROWS = 13
MAZE_W = MAZE_COLS * TILE_SIZE
MAZE_H = MAZE_ROWS * TILE_SIZE
MAZE_X = (LOGICAL_WIDTH - MAZE_W) / 2
MAZE_Y = 100.0

DIR_NONE: Coord = (0, 0)
DIR_UP: Coord = (0, -1)
DIR_DOWN: Coord = (0, 1)
DIR_LEFT: Coord = (-1, 0)
DIR_RIGHT: Coord = (1, 0)
DIRS: tuple[Coord, ...] = (DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT)

# '#' dinding, '.' kristal, 'S' perisai, 'P' pemain, '1' Hunter, '2' Interceptor, '3' Sentinel
LEVEL_MAPS: list[tuple[str, list[str]]] = [
    (
        "Circuit Ring",
        [
            "#####################",
            "#S....#.......#....S#",
            "#.##.##.#####.##.##.#",
            "#.#...............#.#",
            "#.#.###.#   #.###.#.#",
            "#...#...#123#...#...#",
            "###.#.#.#####.#.#.###",
            "#...#.#...P...#.#...#",
            "#.#.#.###.#.###.#.#.#",
            "#.#.......#.......#.#",
            "#.###.##.###.##.###.#",
            "#...................#",
            "#####################",
        ],
    ),
    (
        "Cyber Vault",
        [
            "#####################",
            "#S..#...#...#...#..S#",
            "#.#.#.#.#.#.#.#.#.#.#",
            "#.#...#...#...#...#.#",
            "#.#####.#...#.#####.#",
            "#.....#.#123#.#.....#",
            "#.###.#.#   #.#.###.#",
            "#...#...# # #...#...#",
            "###.#.### P ###.#.###",
            "#...#.....#.....#...#",
            "#.#.#####.#.#####.#.#",
            "#.#.......#.......#.#",
            "#####################",
        ],
    ),
    (
        "Core Matrix",
        [
            "#####################",
            "#S...#...#.#...#...S#",
            "#.##.#.#.#.#.#.#.##.#",
            "#.#..#.#.....#.#..#.#",
            "#.#.##.#.....#.##.#.#",
            "#...#...#123#...#...#",
            "#.#.#.#.#####.#.#.#.#",
            "#.#.#.#...P...#.#.#.#",
            "#.#.#.###.#.###.#.#.#",
            "#.#...#...#...#...#.#",
            "#.##.##.#####.##.##.#",
            "#...................#",
            "#####################",
        ],
    ),
]


@dataclass
class Drone:
    role: str  # chase | ambush | patrol
    name: str
    color: QColor
    spawn: Coord
    pos: Coord
    prev_pos: Coord
    direction: Coord = DIR_UP
    move_progress: float = 0.0
    disabled_timer: float = 0.0
    patrol_points: list[Coord] = field(default_factory=list)
    patrol_idx: int = 0


class CrystalMazeGame:
    """Logika dan renderer game Crystal Maze."""

    def __init__(
        self,
        storage: Storage,
        sound: SoundEngine,
        on_return_menu: Callable[[], None],
    ) -> None:
        self.storage = storage
        self.sound = sound
        self.on_return_menu = on_return_menu

        self.particles = ParticleSystem()
        self.floating = FloatingTextSystem()

        self.elapsed: float = 0.0
        self.state: str = "playing"  # playing | paused | levelclear | gameover | win
        self.score: int = 0
        self.high_score: int = self.storage.get_high_score("maze")
        self.is_new_record: bool = False
        self.lives: int = 3
        self.level_index: int = 0
        self.level_name: str = ""
        self.level_clear_timer: float = 0.0

        self.walls: set[Coord] = set()
        self.crystals: set[Coord] = set()
        self.total_crystals: int = 0
        self.shields: set[Coord] = set()

        self.player_spawn: Coord = (1, 1)
        self.player_pos: Coord = (1, 1)
        self.player_prev: Coord = (1, 1)
        self.player_dir: Coord = DIR_NONE
        self.facing: Coord = DIR_RIGHT
        self.input_buffer: deque[Coord] = deque(maxlen=2)
        self.player_progress: float = 0.0
        self.player_speed: float = 6.2  # kotak per detik

        self.shield_timer: float = 0.0
        self.shield_duration: float = 7.0
        self.invuln_timer: float = 0.0

        self.drones: list[Drone] = []
        self.shake_timer: float = 0.0
        self.shake_intensity: float = 0.0

        self.reset()

    def reset(self) -> None:
        """Memulai ulang permainan dari level 1 dengan 3 nyawa."""
        self.state = "playing"
        self.score = 0
        self.high_score = self.storage.get_high_score("maze")
        self.is_new_record = False
        self.lives = 3
        self.level_index = 0
        self.particles.clear()
        self.floating.clear()
        self._load_level(0)

    def _load_level(self, index: int) -> None:
        self.level_index = index
        name, layout = LEVEL_MAPS[index]
        self.level_name = name
        self.walls.clear()
        self.crystals.clear()
        self.shields.clear()
        self.drones.clear()

        drone_spawns: dict[str, Coord] = {}
        for y, row in enumerate(layout):
            for x, ch in enumerate(row):
                if ch == "#":
                    self.walls.add((x, y))
                elif ch == ".":
                    self.crystals.add((x, y))
                elif ch == "S":
                    self.shields.add((x, y))
                elif ch == "P":
                    self.player_spawn = (x, y)
                elif ch in ("1", "2", "3"):
                    drone_spawns[ch] = (x, y)

        self.total_crystals = len(self.crystals)
        self.shield_timer = 0.0
        self.invuln_timer = 1.0
        self.input_buffer.clear()

        patrol_candidates = [
            (1, 1),
            (MAZE_COLS - 2, 1),
            (MAZE_COLS - 2, MAZE_ROWS - 2),
            (1, MAZE_ROWS - 2),
        ]
        patrol_loop = [p for p in patrol_candidates if p not in self.walls]

        specs = [
            ("1", "chase", "HUNTER", CRIMSON),
            ("2", "ambush", "INTERCEPTOR", MAGENTA),
            ("3", "patrol", "SENTINEL", AMBER),
        ]
        for key, role, dname, col in specs:
            sp = drone_spawns.get(key, (MAZE_COLS // 2, MAZE_ROWS // 2))
            self.drones.append(
                Drone(
                    role=role,
                    name=dname,
                    color=col,
                    spawn=sp,
                    pos=sp,
                    prev_pos=sp,
                    patrol_points=patrol_loop,
                )
            )

        self._reset_entities()

    def _reset_entities(self) -> None:
        self.player_pos = self.player_spawn
        self.player_prev = self.player_spawn
        self.player_dir = DIR_NONE
        self.player_progress = 0.0
        self.facing = DIR_RIGHT
        for d in self.drones:
            d.pos = d.spawn
            d.prev_pos = d.spawn
            d.move_progress = 0.0
            d.disabled_timer = 0.0
            d.direction = DIR_UP

    @staticmethod
    def _tile_center(cell: Coord) -> QPointF:
        return QPointF(
            MAZE_X + (cell[0] + 0.5) * TILE_SIZE,
            MAZE_Y + (cell[1] + 0.5) * TILE_SIZE,
        )

    def _is_walkable(self, cell: Coord) -> bool:
        x, y = cell
        return 0 <= x < MAZE_COLS and 0 <= y < MAZE_ROWS and cell not in self.walls

    def _next_step_bfs(self, start: Coord, goal: Coord, avoid: set[Coord] | None = None) -> Coord:
        """Mencari langkah pertama terpendek menuju goal menggunakan BFS."""
        if start == goal:
            return DIR_NONE
        queue: deque[tuple[Coord, Coord]] = deque()
        visited: set[Coord] = {start}
        for d in DIRS:
            nxt = (start[0] + d[0], start[1] + d[1])
            if self._is_walkable(nxt) and (avoid is None or nxt not in avoid):
                queue.append((nxt, d))
                visited.add(nxt)
        while queue:
            cur, first_dir = queue.popleft()
            if cur == goal:
                return first_dir
            for d in DIRS:
                nxt = (cur[0] + d[0], cur[1] + d[1])
                if nxt not in visited and self._is_walkable(nxt):
                    visited.add(nxt)
                    queue.append((nxt, first_dir))
        return DIR_NONE

    def _has_line_of_sight(self, a: Coord, b: Coord, max_dist: int = 4) -> bool:
        if a[0] == b[0] and abs(a[1] - b[1]) <= max_dist:
            step = 1 if b[1] > a[1] else -1
            for y in range(a[1] + step, b[1], step):
                if (a[0], y) in self.walls:
                    return False
            return True
        if a[1] == b[1] and abs(a[0] - b[0]) <= max_dist:
            step = 1 if b[0] > a[0] else -1
            for x in range(a[0] + step, b[0], step):
                if (x, a[1]) in self.walls:
                    return False
            return True
        return False

    def handle_key(self, key: Qt.Key) -> None:
        """Menangani input keyboard pemain."""
        if key == Qt.Key.Key_Escape:
            self.sound.play("select")
            self.on_return_menu()
            return
        if key == Qt.Key.Key_R:
            self.sound.play("select")
            self.reset()
            return
        if key == Qt.Key.Key_P:
            if self.state == "playing":
                self.state = "paused"
                self.sound.play("select")
            elif self.state == "paused":
                self.state = "playing"
                self.sound.play("select")
            return
        if self.state in ("gameover", "win"):
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                self.sound.play("select")
                self.reset()
            return
        if self.state != "playing":
            return

        new_dir: Coord | None = None
        if key in (Qt.Key.Key_Up, Qt.Key.Key_W):
            new_dir = DIR_UP
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_S):
            new_dir = DIR_DOWN
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_A):
            new_dir = DIR_LEFT
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_D):
            new_dir = DIR_RIGHT

        if new_dir is not None:
            if not self.input_buffer or self.input_buffer[-1] != new_dir:
                self.input_buffer.append(new_dir)

    def update(self, dt: float) -> None:
        """Memperbarui pergerakan pemain, AI drone, perisai, dan partikel."""
        self.elapsed += dt
        self.particles.update(dt)
        self.floating.update(dt)

        if self.shake_timer > 0:
            self.shake_timer = max(0.0, self.shake_timer - dt)

        if self.state == "levelclear":
            self.level_clear_timer -= dt
            if self.level_clear_timer <= 0:
                self._load_level(self.level_index + 1)
                self.state = "playing"
            return

        if self.state != "playing":
            return

        if self.shield_timer > 0:
            self.shield_timer = max(0.0, self.shield_timer - dt)
        if self.invuln_timer > 0:
            self.invuln_timer = max(0.0, self.invuln_timer - dt)

        self._update_player(dt)
        self._update_drones(dt)
        self._check_collisions()

    def _update_player(self, dt: float) -> None:
        # Coba langsung belok bila pemain baru diam
        if self.player_dir == DIR_NONE and self.input_buffer:
            while self.input_buffer:
                cand = self.input_buffer[0]
                nxt = (self.player_pos[0] + cand[0], self.player_pos[1] + cand[1])
                if self._is_walkable(nxt):
                    self.player_dir = self.input_buffer.popleft()
                    self.facing = self.player_dir
                    self.player_prev = self.player_pos
                    self.player_pos = nxt
                    self.player_progress = 0.0
                    break
                self.input_buffer.popleft()

        if self.player_dir == DIR_NONE:
            return

        self.player_progress += dt * self.player_speed
        if self.player_progress >= 1.0:
            self.player_progress -= 1.0
            self._collect_at(self.player_pos)
            if self.state != "playing":
                return

            # Utamakan belokan dari input buffer jika jalur sudah terbuka
            turned = False
            for i in range(len(self.input_buffer)):
                cand = self.input_buffer[i]
                nxt = (self.player_pos[0] + cand[0], self.player_pos[1] + cand[1])
                if self._is_walkable(nxt):
                    self.player_dir = cand
                    self.facing = cand
                    self.input_buffer = deque(list(self.input_buffer)[i + 1 :], maxlen=2)
                    self.player_prev = self.player_pos
                    self.player_pos = nxt
                    turned = True
                    break

            if not turned:
                nxt = (self.player_pos[0] + self.player_dir[0], self.player_pos[1] + self.player_dir[1])
                if self._is_walkable(nxt):
                    self.player_prev = self.player_pos
                    self.player_pos = nxt
                else:
                    self.player_prev = self.player_pos
                    self.player_dir = DIR_NONE
                    self.player_progress = 0.0

    def _collect_at(self, cell: Coord) -> None:
        if cell in self.crystals:
            self.crystals.remove(cell)
            self.score += 20
            pos = self._tile_center(cell)
            self.particles.spawn_burst(pos.x(), pos.y(), CYAN, count=12, speed_max=170)
            self.floating.spawn(pos.x(), pos.y() - 8, "+20", CYAN, size=15)
            self.sound.play("crystal")
            if self.score > self.high_score:
                self.high_score = self.score

            if not self.crystals:
                self._on_level_cleared()
                return

        if cell in self.shields:
            self.shields.remove(cell)
            self.score += 50
            self.shield_timer = self.shield_duration
            pos = self._tile_center(cell)
            self.particles.spawn_burst(pos.x(), pos.y(), EMERALD, count=22, speed_max=230)
            self.particles.spawn_ring(pos.x(), pos.y(), EMERALD, max_radius=64.0)
            self.floating.spawn(pos.x(), pos.y() - 12, "PERISAI AKTIF!", EMERALD, size=18, life=1.1)
            self.sound.play("shield")
            if self.score > self.high_score:
                self.high_score = self.score

    def _on_level_cleared(self) -> None:
        self.score += 150
        if self.level_index + 1 >= len(LEVEL_MAPS):
            self.score += self.lives * 100
            self.state = "win"
            self.is_new_record = self.storage.update_high_score("maze", self.score)
            self.high_score = self.storage.get_high_score("maze")
            self.sound.play("win")
        else:
            self.state = "levelclear"
            self.level_clear_timer = 1.6
            self.sound.play("level")
            self.particles.spawn_ring(MAZE_X + MAZE_W / 2, MAZE_Y + MAZE_H / 2, EMERALD, max_radius=180.0, life=0.7)

    def _update_drones(self, dt: float) -> None:
        level_boost = self.level_index * 0.45
        shield_active = self.shield_timer > 0

        for d in self.drones:
            if d.disabled_timer > 0:
                d.disabled_timer = max(0.0, d.disabled_timer - dt)
                if d.disabled_timer == 0.0:
                    d.pos = d.spawn
                    d.prev_pos = d.spawn
                    d.move_progress = 0.0
                    pos = self._tile_center(d.spawn)
                    self.particles.spawn_ring(pos.x(), pos.y(), d.color, max_radius=36.0)
                continue

            base_speed = 3.0 + level_boost
            if d.role == "ambush":
                base_speed -= 0.15
            elif d.role == "patrol":
                base_speed -= 0.35
            speed = base_speed * (0.68 if shield_active else 1.0)

            d.move_progress += dt * speed
            if d.move_progress >= 1.0:
                d.move_progress -= 1.0
                d.prev_pos = d.pos
                d.direction = self._choose_drone_dir(d, shield_active)
                nxt = (d.pos[0] + d.direction[0], d.pos[1] + d.direction[1])
                if self._is_walkable(nxt):
                    d.pos = nxt

    def _choose_drone_dir(self, drone: Drone, fleeing: bool) -> Coord:
        options = [d for d in DIRS if self._is_walkable((drone.pos[0] + d[0], drone.pos[1] + d[1]))]
        if not options:
            return DIR_NONE

        if fleeing:
            # Menjauh dari pemain saat perisai aktif
            best_dir = max(
                options,
                key=lambda d: abs(drone.pos[0] + d[0] - self.player_pos[0])
                + abs(drone.pos[1] + d[1] - self.player_pos[1]),
            )
            return best_dir

        target = self.player_pos
        if drone.role == "ambush":
            # Menghadang 4 kotak di depan arah hadap pemain
            tx = max(1, min(MAZE_COLS - 2, self.player_pos[0] + self.facing[0] * 4))
            ty = max(1, min(MAZE_ROWS - 2, self.player_pos[1] + self.facing[1] * 4))
            if (tx, ty) not in self.walls:
                target = (tx, ty)
        elif drone.role == "patrol":
            if self._has_line_of_sight(drone.pos, self.player_pos, max_dist=4):
                target = self.player_pos
            elif drone.patrol_points:
                goal = drone.patrol_points[drone.patrol_idx]
                if drone.pos == goal:
                    drone.patrol_idx = (drone.patrol_idx + 1) % len(drone.patrol_points)
                    goal = drone.patrol_points[drone.patrol_idx]
                target = goal

        step = self._next_step_bfs(drone.pos, target)
        if step in options:
            return step
        return random.choice(options)

    def _player_visual_pos(self) -> QPointF:
        t = self.player_progress if self.player_dir != DIR_NONE else 1.0
        px = lerp(self.player_prev[0], self.player_pos[0], t)
        py = lerp(self.player_prev[1], self.player_pos[1], t)
        return QPointF(MAZE_X + (px + 0.5) * TILE_SIZE, MAZE_Y + (py + 0.5) * TILE_SIZE)

    def _drone_visual_pos(self, drone: Drone) -> QPointF:
        t = max(0.0, min(1.0, drone.move_progress))
        dx = lerp(drone.prev_pos[0], drone.pos[0], t)
        dy = lerp(drone.prev_pos[1], drone.pos[1], t)
        return QPointF(MAZE_X + (dx + 0.5) * TILE_SIZE, MAZE_Y + (dy + 0.5) * TILE_SIZE)

    def _check_collisions(self) -> None:
        ppos = self._player_visual_pos()
        for d in self.drones:
            if d.disabled_timer > 0:
                continue
            dpos = self._drone_visual_pos(d)
            dist = math.hypot(ppos.x() - dpos.x(), ppos.y() - dpos.y())
            if dist < TILE_SIZE * 0.58:
                if self.shield_timer > 0:
                    # Nonaktifkan drone!
                    d.disabled_timer = 4.0
                    self.score += 100
                    self.particles.spawn_burst(dpos.x(), dpos.y(), EMERALD, count=24, speed_max=250)
                    self.particles.spawn_ring(dpos.x(), dpos.y(), EMERALD, max_radius=54.0)
                    self.floating.spawn(dpos.x(), dpos.y() - 12, "DRONE OFF +100", EMERALD, size=16)
                    self.sound.play("disable")
                    if self.score > self.high_score:
                        self.high_score = self.score
                elif self.invuln_timer <= 0:
                    self._on_player_hit(ppos)
                    return

    def _on_player_hit(self, pos: QPointF) -> None:
        self.lives -= 1
        self.shake_timer = 0.35
        self.shake_intensity = 9.0
        self.particles.spawn_burst(pos.x(), pos.y(), CRIMSON, count=28, speed_max=260)
        self.particles.spawn_ring(pos.x(), pos.y(), CRIMSON, max_radius=68.0)

        if self.lives <= 0:
            self.state = "gameover"
            self.is_new_record = self.storage.update_high_score("maze", self.score)
            self.high_score = self.storage.get_high_score("maze")
            self.sound.play("gameover")
        else:
            self.sound.play("hurt")
            self.invuln_timer = 1.8
            self.floating.spawn(pos.x(), pos.y() - 14, f"NYAWA: {self.lives}", CRIMSON, size=18)
            self._reset_entities()

    def draw(self, painter: QPainter) -> None:
        """Menggambar seluruh layar Crystal Maze."""
        draw_background(painter, self.elapsed, MAGENTA)

        painter.save()
        if self.shake_timer > 0:
            mag = self.shake_intensity * (self.shake_timer / 0.35)
            painter.translate(random.uniform(-mag, mag), random.uniform(-mag, mag))

        self._draw_hud(painter)
        self._draw_maze_board(painter)
        self._draw_pickups(painter)
        self._draw_drones(painter)
        self._draw_player(painter)

        self.particles.draw(painter)
        self.floating.draw(painter)
        painter.restore()

        # Legenda drone singkat di bawah
        painter.setFont(make_font(12))
        painter.setPen(TEXT_MUTED)
        painter.drawText(
            QRectF(MAZE_X, MAZE_Y + MAZE_H + 10, MAZE_W, 24),
            Qt.AlignmentFlag.AlignCenter,
            "Hunter (Merah): Mengejar   |   Interceptor (Pink): Menghadang   |   Sentinel (Kuning): Patroli   |   Esc: Menu",
        )

        if self.state == "levelclear":
            draw_overlay_panel(
                painter,
                f"LEVEL {self.level_index + 1} SELESAI",
                f"Bersiap menuju {LEVEL_MAPS[self.level_index + 1][0]}...",
                EMERALD,
                [("SKOR", str(self.score)), ("NYAWA", str(self.lives))],
                [],
            )
        elif self.state == "paused":
            draw_overlay_panel(
                painter,
                "JEDA",
                f"Level {self.level_index + 1}: {self.level_name}",
                MAGENTA,
                [("SKOR", str(self.score)), ("KRISTAL", f"{self.total_crystals - len(self.crystals)}/{self.total_crystals}"), ("NYAWA", str(self.lives))],
                [("P", "Lanjutkan"), ("R", "Mulai ulang"), ("ESC", "Kembali ke menu")],
            )
        elif self.state == "gameover":
            subtitle = "Semua nyawa habis  (REKOR BARU!)" if self.is_new_record else "Semua nyawa habis"
            draw_overlay_panel(
                painter,
                "GAME OVER",
                subtitle,
                CRIMSON,
                [("SKOR", str(self.score)), ("LEVEL", f"{self.level_index + 1}/{len(LEVEL_MAPS)}"), ("TERBAIK", str(self.high_score))],
                [("ENTER / R", "Main lagi"), ("ESC", "Kembali ke menu")],
            )
        elif self.state == "win":
            subtitle = "Seluruh labirin berhasil diselesaikan!  (REKOR BARU!)" if self.is_new_record else "Seluruh labirin berhasil diselesaikan!"
            draw_overlay_panel(
                painter,
                "MENANG!",
                subtitle,
                EMERALD,
                [("SKOR AKHIR", str(self.score)), ("SISA NYAWA", str(self.lives)), ("TERBAIK", str(self.high_score))],
                [("ENTER / R", "Main lagi"), ("ESC", "Kembali ke menu")],
            )

    def _draw_hud(self, painter: QPainter) -> None:
        painter.setFont(make_font(21, bold=True))
        painter.setPen(MAGENTA)
        painter.drawText(
            QRectF(MAZE_X, 34, 210, 38),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "CRYSTAL MAZE",
        )

        cy = 26.0
        collected = self.total_crystals - len(self.crystals)
        draw_hud_chip(painter, QRectF(MAZE_X + 216, cy, 132, 52), "SKOR", str(self.score), CYAN)
        draw_hud_chip(painter, QRectF(MAZE_X + 360, cy, 132, 52), "TERBAIK", str(self.high_score), AMBER)
        draw_hud_chip(painter, QRectF(MAZE_X + 504, cy, 132, 52), "KRISTAL", f"{collected}/{self.total_crystals}", CYAN)
        draw_hud_chip(painter, QRectF(MAZE_X + 648, cy, 126, 52), "LEVEL", f"{self.level_index + 1}/{len(LEVEL_MAPS)}", MAGENTA)
        lives_str = "♥ " * self.lives if self.lives > 0 else "0"
        draw_hud_chip(painter, QRectF(MAZE_X + 786, cy, 138, 52), "NYAWA", lives_str.strip(), CRIMSON)

    def _draw_maze_board(self, painter: QPainter) -> None:
        board_rect = QRectF(MAZE_X, MAZE_Y, MAZE_W, MAZE_H)
        bg = QLinearGradient(board_rect.topLeft(), board_rect.bottomRight())
        bg.setColorAt(0.0, QColor(9, 12, 27, 244))
        bg.setColorAt(1.0, QColor(5, 7, 18, 248))
        painter.setBrush(bg)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(board_rect, 12.0, 12.0)

        # Dinding labirin bergaya sirkuit neon
        for wx, wy in self.walls:
            r = QRectF(MAZE_X + wx * TILE_SIZE + 2, MAZE_Y + wy * TILE_SIZE + 2, TILE_SIZE - 4, TILE_SIZE - 4)
            painter.setBrush(QColor(22, 28, 62, 235))
            painter.setPen(QPen(color_with_alpha(CYAN, 130), 1.6))
            painter.drawRoundedRect(r, 6.0, 6.0)
            inner = r.adjusted(5, 5, -5, -5)
            painter.setPen(QPen(color_with_alpha(VIOLET, 65), 1.0))
            painter.drawRoundedRect(inner, 3.0, 3.0)

        draw_glow_rect(painter, board_rect, MAGENTA, radius=12.0, glow_layers=2, pen_width=1.8)

    def _draw_pickups(self, painter: QPainter) -> None:
        # Kristal
        for idx, (cx, cy) in enumerate(self.crystals):
            pos = self._tile_center((cx, cy))
            pulse = 1.0 + 0.14 * math.sin(self.elapsed * 4.5 + idx * 0.45)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color_with_alpha(CYAN, 52))
            painter.drawEllipse(pos, 10.5 * pulse, 10.5 * pulse)
            poly = QPolygonF([
                QPointF(pos.x(), pos.y() - 8.0 * pulse),
                QPointF(pos.x() + 5.8 * pulse, pos.y()),
                QPointF(pos.x(), pos.y() + 8.0 * pulse),
                QPointF(pos.x() - 5.8 * pulse, pos.y()),
            ])
            painter.setBrush(CYAN)
            painter.drawPolygon(poly)
            painter.setBrush(TEXT_PRIMARY)
            painter.drawEllipse(pos + QPointF(-1.2, -1.8), 1.8, 1.8)

        # Item perisai
        for sx, sy in self.shields:
            pos = self._tile_center((sx, sy))
            pulse = 1.0 + 0.16 * math.sin(self.elapsed * 5.2)
            draw_glow_circle(painter, pos, 10.0 * pulse, EMERALD)
            hex_pts = QPolygonF()
            for i in range(6):
                ang = -math.pi / 2 + i * (math.tau / 6) + self.elapsed * 1.3
                hex_pts.append(QPointF(pos.x() + math.cos(ang) * 11.0 * pulse, pos.y() + math.sin(ang) * 11.0 * pulse))
            painter.setBrush(QColor(0, 62, 46, 220))
            painter.setPen(QPen(EMERALD, 2.2))
            painter.drawPolygon(hex_pts)
            painter.setBrush(TEXT_PRIMARY)
            painter.drawEllipse(pos, 3.2, 3.2)

    def _draw_player(self, painter: QPainter) -> None:
        pos = self._player_visual_pos()
        painter.save()
        if self.invuln_timer > 0 and int(self.elapsed * 14) % 2 == 0:
            painter.setOpacity(0.45)

        # Aura perisai aktif
        if self.shield_timer > 0:
            blink = 1.0 if self.shield_timer > 2.0 or int(self.elapsed * 12) % 2 == 0 else 0.35
            painter.save()
            painter.setBrush(color_with_alpha(EMERALD, int(36 * blink)))
            painter.setPen(QPen(color_with_alpha(EMERALD, int(230 * blink)), 2.5))
            r = 21.0 + math.sin(self.elapsed * 8.0) * 1.5
            painter.drawEllipse(pos, r, r)
            ratio = self.shield_timer / self.shield_duration
            arc_rect = QRectF(pos.x() - 25, pos.y() - 25, 50, 50)
            painter.setPen(QPen(color_with_alpha(TEXT_PRIMARY, int(190 * blink)), 2.0))
            painter.drawArc(arc_rect, 90 * 16, int(-ratio * 360 * 16))
            painter.restore()

        # Antena robot
        bob = math.sin(self.elapsed * 7.0) * 1.2
        painter.setPen(QPen(CYAN, 2.0))
        painter.drawLine(QPointF(pos.x(), pos.y() - 12 + bob), QPointF(pos.x(), pos.y() - 19 + bob))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(EMERALD if self.shield_timer > 0 else TEXT_PRIMARY)
        painter.drawEllipse(QPointF(pos.x(), pos.y() - 20 + bob), 3.0, 3.0)

        # Badan robot
        body_rect = QRectF(pos.x() - 13, pos.y() - 11 + bob, 26, 22)
        painter.setBrush(color_with_alpha(CYAN, 58))
        painter.drawRoundedRect(body_rect.adjusted(-4, -4, 4, 4), 10, 10)
        painter.setBrush(QColor("#E3F9FF"))
        painter.setPen(QPen(CYAN, 2.0))
        painter.drawRoundedRect(body_rect, 7.0, 7.0)

        # Visor dan mata mengikuti arah hadap
        fx, fy = self.facing
        visor = QRectF(pos.x() - 9 + fx * 1.5, pos.y() - 6 + bob + fy * 1.2, 18, 9)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#091126"))
        painter.drawRoundedRect(visor, 3.5, 3.5)
        painter.setBrush(EMERALD if self.shield_timer > 0 else CYAN)
        painter.drawEllipse(QPointF(visor.center().x() - 4 + fx * 1.1, visor.center().y() + fy * 0.6), 2.3, 2.3)
        painter.drawEllipse(QPointF(visor.center().x() + 4 + fx * 1.1, visor.center().y() + fy * 0.6), 2.3, 2.3)
        painter.restore()

    def _draw_drones(self, painter: QPainter) -> None:
        shield_active = self.shield_timer > 0
        for d in self.drones:
            if d.disabled_timer > 0:
                sp = self._tile_center(d.spawn)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(color_with_alpha(d.color, 95), 1.6, Qt.PenStyle.DashLine))
                painter.drawEllipse(sp, 11.0, 11.0)
                continue

            pos = self._drone_visual_pos(d)
            col = VIOLET if shield_active else d.color
            if shield_active and self.shield_timer < 2.0 and int(self.elapsed * 12) % 2 == 0:
                col = d.color

            hover = math.sin(self.elapsed * 5.5 + d.spawn[0]) * 1.6
            cpos = QPointF(pos.x(), pos.y() + hover)
            draw_glow_circle(painter, cpos, 10.5, col)

            # Sayap samping drone
            painter.setPen(QPen(col, 2.0))
            painter.drawLine(cpos + QPointF(-16, -2), cpos + QPointF(-9, -2))
            painter.drawLine(cpos + QPointF(9, -2), cpos + QPointF(16, -2))

            # Badan bulat drone
            painter.setBrush(QColor("#0F132B"))
            painter.setPen(QPen(col, 2.4))
            painter.drawEllipse(cpos, 11.5, 11.5)

            # Mata/lensa drone
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(TEXT_PRIMARY if shield_active else col)
            painter.drawEllipse(cpos + QPointF(d.direction[0] * 2.2, d.direction[1] * 2.2), 4.2, 4.2)
            painter.setBrush(QColor("#070914"))
            painter.drawEllipse(cpos + QPointF(d.direction[0] * 2.8, d.direction[1] * 2.8), 1.8, 1.8)
