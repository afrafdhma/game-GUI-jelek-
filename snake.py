"""Game 1: Neon Snake dengan interpolasi mulus, input buffer, bonus waktu, dan rintangan."""

from __future__ import annotations

import math
import random
from collections import deque
from typing import Callable

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF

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
    ParticleSystem,
    FloatingTextSystem,
    SoundEngine,
    color_with_alpha,
    draw_background,
    draw_glow_circle,
    draw_glow_rect,
    draw_glow_text,
    draw_hud_chip,
    draw_overlay_panel,
    lerp,
    lerp_color,
    make_font,
)
from storage import Storage

Coord = tuple[int, int]

GRID_COLS = 28
GRID_ROWS = 16
CELL_SIZE = 36
BOARD_W = GRID_COLS * CELL_SIZE
BOARD_H = GRID_ROWS * CELL_SIZE
BOARD_X = (LOGICAL_WIDTH - BOARD_W) / 2
BOARD_Y = 98.0

DIR_UP: Coord = (0, -1)
DIR_DOWN: Coord = (0, 1)
DIR_LEFT: Coord = (-1, 0)
DIR_RIGHT: Coord = (1, 0)


class SnakeGame:
    """Logika dan renderer game Neon Snake."""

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
        self.state: str = "playing"  # playing | paused | gameover
        self.score: int = 0
        self.level: int = 1
        self.high_score: int = self.storage.get_high_score("snake")
        self.is_new_record: bool = False

        self.snake: list[Coord] = []
        self.prev_snake: list[Coord] = []
        self.direction: Coord = DIR_RIGHT
        self.input_buffer: deque[Coord] = deque(maxlen=2)

        self.move_progress: float = 0.0
        self.move_interval: float = 0.145
        self.foods_eaten: int = 0

        self.food: Coord = (0, 0)
        self.bonus_food: Coord | None = None
        self.bonus_timer: float = 0.0
        self.bonus_duration: float = 7.0
        self.obstacles: set[Coord] = set()
        self.obstacle_flash: float = 0.0

        self.shake_timer: float = 0.0
        self.shake_intensity: float = 0.0
        self.gameover_reason: str = ""

        self.reset()

    def reset(self) -> None:
        """Memulai ulang permainan Neon Snake dari awal."""
        self.state = "playing"
        self.score = 0
        self.level = 1
        self.high_score = self.storage.get_high_score("snake")
        self.is_new_record = False
        self.foods_eaten = 0
        self.gameover_reason = ""

        start_x, start_y = GRID_COLS // 2, GRID_ROWS // 2
        self.snake = [
            (start_x, start_y),
            (start_x - 1, start_y),
            (start_x - 2, start_y),
            (start_x - 3, start_y),
        ]
        self.prev_snake = list(self.snake)
        self.direction = DIR_RIGHT
        self.input_buffer.clear()

        self.move_progress = 0.0
        self.move_interval = self._compute_interval(1)
        self.obstacles.clear()
        self.obstacle_flash = 0.0
        self.bonus_food = None
        self.bonus_timer = 0.0
        self.shake_timer = 0.0
        self.shake_intensity = 0.0
        self.particles.clear()
        self.floating.clear()

        self._spawn_food()

    @staticmethod
    def _compute_interval(level: int) -> float:
        """Kecepatan meningkat bertahap tiap level, dibatasi agar tetap adil."""
        return max(0.068, 0.148 - (level - 1) * 0.0095)

    @staticmethod
    def _cell_center(cell: Coord) -> QPointF:
        return QPointF(
            BOARD_X + (cell[0] + 0.5) * CELL_SIZE,
            BOARD_Y + (cell[1] + 0.5) * CELL_SIZE,
        )

    def _random_free_cell(self, avoid_head_radius: int = 0) -> Coord | None:
        occupied = set(self.snake) | self.obstacles | {self.food}
        if self.bonus_food is not None:
            occupied.add(self.bonus_food)
        head_x, head_y = self.snake[0]
        candidates: list[Coord] = []
        for y in range(GRID_ROWS):
            for x in range(GRID_COLS):
                if (x, y) in occupied:
                    continue
                if avoid_head_radius > 0:
                    if abs(x - head_x) + abs(y - head_y) <= avoid_head_radius:
                        continue
                candidates.append((x, y))
        return random.choice(candidates) if candidates else None

    def _spawn_food(self) -> None:
        cell = self._random_free_cell()
        if cell is not None:
            self.food = cell

    def _spawn_bonus_food(self) -> None:
        cell = self._random_free_cell(avoid_head_radius=2)
        if cell is not None:
            self.bonus_food = cell
            self.bonus_timer = self.bonus_duration
            pos = self._cell_center(cell)
            self.particles.spawn_ring(pos.x(), pos.y(), AMBER, max_radius=42.0)

    def _add_obstacles(self, count: int) -> None:
        """Menambahkan rintangan aman mulai level 3."""
        added = 0
        for _ in range(count):
            cell = self._random_free_cell(avoid_head_radius=4)
            if cell is None:
                break
            # Hindari menempel di tepi pintu masuk agar tidak membentuk jebakan sempit
            cx, cy = cell
            if 1 <= cx <= GRID_COLS - 2 and 1 <= cy <= GRID_ROWS - 2:
                self.obstacles.add(cell)
                pos = self._cell_center(cell)
                self.particles.spawn_ring(pos.x(), pos.y(), MAGENTA, max_radius=46.0)
                added += 1
        if added > 0:
            self.obstacle_flash = 0.6

    def _queue_direction(self, new_dir: Coord) -> None:
        last_dir = self.input_buffer[-1] if self.input_buffer else self.direction
        # Tolak arah berlawanan 180 derajat maupun duplikat
        if new_dir == last_dir or (new_dir[0] == -last_dir[0] and new_dir[1] == -last_dir[1]):
            return
        self.input_buffer.append(new_dir)

    def handle_key(self, key: Qt.Key) -> None:
        """Menangani input keyboard termasuk buffer arah, pause, restart, dan menu."""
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
        if self.state == "gameover":
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                self.sound.play("select")
                self.reset()
            return
        if self.state != "playing":
            return

        if key in (Qt.Key.Key_Up, Qt.Key.Key_W):
            self._queue_direction(DIR_UP)
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_S):
            self._queue_direction(DIR_DOWN)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_A):
            self._queue_direction(DIR_LEFT)
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_D):
            self._queue_direction(DIR_RIGHT)

    def update(self, dt: float) -> None:
        """Memperbarui animasi, partikel, bonus timer, dan langkah ular."""
        self.elapsed += dt
        self.particles.update(dt)
        self.floating.update(dt)

        if self.shake_timer > 0:
            self.shake_timer = max(0.0, self.shake_timer - dt)
        if self.obstacle_flash > 0:
            self.obstacle_flash = max(0.0, self.obstacle_flash - dt)

        if self.state != "playing":
            return

        # Hitung mundur makanan bonus
        if self.bonus_food is not None:
            self.bonus_timer -= dt
            if self.bonus_timer <= 0:
                pos = self._cell_center(self.bonus_food)
                self.particles.spawn_burst(pos.x(), pos.y(), AMBER, count=8, speed_max=110)
                self.bonus_food = None

        self.move_progress += dt / self.move_interval
        while self.move_progress >= 1.0 and self.state == "playing":
            self.move_progress -= 1.0
            self._step_snake()

    def _step_snake(self) -> None:
        """Memajukan ular satu kotak dan mengecek tabrakan/makanan."""
        if self.input_buffer:
            self.direction = self.input_buffer.popleft()

        hx, hy = self.snake[0]
        nx, ny = hx + self.direction[0], hy + self.direction[1]
        new_head: Coord = (nx, ny)

        # Cek tabrakan dinding
        if not (0 <= nx < GRID_COLS and 0 <= ny < GRID_ROWS):
            self._trigger_gameover("Menabrak dinding arena!")
            return

        # Cek tabrakan rintangan
        if new_head in self.obstacles:
            self._trigger_gameover("Menabrak rintangan neon!")
            return

        will_eat_food = new_head == self.food
        will_eat_bonus = self.bonus_food is not None and new_head == self.bonus_food
        body_to_check = self.snake if (will_eat_food or will_eat_bonus) else self.snake[:-1]

        # Cek tabrakan badan sendiri
        if new_head in body_to_check:
            self._trigger_gameover("Menabrak badan sendiri!")
            return

        # Simpan posisi sebelumnya untuk interpolasi mulus
        self.prev_snake = list(self.snake)
        self.snake.insert(0, new_head)

        if will_eat_food:
            self._on_eat_regular(new_head)
        elif will_eat_bonus:
            self._on_eat_bonus(new_head)
        else:
            self.snake.pop()

        # Pastikan panjang prev_snake selalu >= len(snake) untuk interpolasi
        while len(self.prev_snake) < len(self.snake):
            self.prev_snake.append(self.prev_snake[-1])

    def _on_eat_regular(self, cell: Coord) -> None:
        self.score += 10
        self.foods_eaten += 1
        pos = self._cell_center(cell)
        self.particles.spawn_burst(pos.x(), pos.y(), CYAN, count=14)
        self.particles.spawn_ring(pos.x(), pos.y(), CYAN, max_radius=36.0)
        self.floating.spawn(pos.x(), pos.y() - 10, "+10", CYAN, size=17)
        self.sound.play("eat")

        self._check_level_up()
        self._spawn_food()

        if self.bonus_food is None and self.foods_eaten % 4 == 0:
            self._spawn_bonus_food()

    def _on_eat_bonus(self, cell: Coord) -> None:
        self.score += 50
        pos = self._cell_center(cell)
        self.particles.spawn_burst(pos.x(), pos.y(), AMBER, count=26, speed_max=260)
        self.particles.spawn_ring(pos.x(), pos.y(), AMBER, max_radius=62.0)
        self.floating.spawn(pos.x(), pos.y() - 14, "+50 BONUS!", AMBER, size=21, life=1.0)
        self.sound.play("bonus")
        self.bonus_food = None
        self._check_level_up()

    def _check_level_up(self) -> None:
        target_level = 1 + self.score // 50
        if target_level > self.level:
            self.level = target_level
            self.move_interval = self._compute_interval(self.level)
            self.floating.spawn(
                BOARD_X + BOARD_W / 2,
                BOARD_Y + 46,
                f"LEVEL {self.level}!",
                EMERALD,
                size=26,
                life=1.15,
            )
            self.sound.play("level")
            # Rintangan muncul mulai level 3
            if self.level == 3:
                self._add_obstacles(4)
            elif self.level > 3 and len(self.obstacles) < 18:
                self._add_obstacles(2)

        if self.score > self.high_score:
            self.high_score = self.score

    def _trigger_gameover(self, reason: str) -> None:
        self.state = "gameover"
        self.gameover_reason = reason
        self.shake_timer = 0.35
        self.shake_intensity = 9.0
        head_pos = self._cell_center(self.snake[0])
        self.particles.spawn_burst(head_pos.x(), head_pos.y(), CRIMSON, count=30, speed_max=280)
        self.particles.spawn_ring(head_pos.x(), head_pos.y(), CRIMSON, max_radius=74.0)
        self.is_new_record = self.storage.update_high_score("snake", self.score)
        self.high_score = self.storage.get_high_score("snake")
        self.sound.play("gameover")

    def draw(self, painter: QPainter) -> None:
        """Menggambar HUD, arena, ular bergradien, makanan, rintangan, dan overlay."""
        draw_background(painter, self.elapsed, CYAN)

        # Efek getar singkat saat game over
        painter.save()
        if self.shake_timer > 0:
            mag = self.shake_intensity * (self.shake_timer / 0.35)
            painter.translate(random.uniform(-mag, mag), random.uniform(-mag, mag))

        self._draw_hud(painter)
        self._draw_board(painter)
        self._draw_obstacles(painter)
        self._draw_foods(painter)
        self._draw_snake(painter)

        self.particles.draw(painter)
        self.floating.draw(painter)
        painter.restore()

        # Hint kontrol singkat di bawah
        painter.setFont(make_font(12))
        painter.setPen(TEXT_MUTED)
        painter.drawText(
            QRectF(BOARD_X, BOARD_Y + BOARD_H + 12, BOARD_W, 24),
            Qt.AlignmentFlag.AlignCenter,
            "Panah / WASD: Gerak    |    P: Pause    |    R: Restart    |    Esc: Menu",
        )

        if self.state == "paused":
            draw_overlay_panel(
                painter,
                "JEDA",
                "Permainan dihentikan sementara",
                CYAN,
                [("SKOR", str(self.score)), ("LEVEL", str(self.level)), ("TERBAIK", str(self.high_score))],
                [("P", "Lanjutkan"), ("R", "Mulai ulang"), ("ESC", "Kembali ke menu")],
            )
        elif self.state == "gameover":
            subtitle = f"{self.gameover_reason}  (REKOR BARU!)" if self.is_new_record else self.gameover_reason
            draw_overlay_panel(
                painter,
                "GAME OVER",
                subtitle,
                CRIMSON,
                [("SKOR", str(self.score)), ("PANJANG", str(len(self.snake))), ("TERBAIK", str(self.high_score))],
                [("ENTER / R", "Main lagi"), ("ESC", "Kembali ke menu")],
            )

    def _draw_hud(self, painter: QPainter) -> None:
        painter.setFont(make_font(22, bold=True))
        painter.setPen(CYAN)
        painter.drawText(
            QRectF(BOARD_X, 34, 240, 38),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "NEON SNAKE",
        )

        chip_y = 26.0
        draw_hud_chip(painter, QRectF(BOARD_X + 260, chip_y, 148, 52), "SKOR", str(self.score), CYAN)
        draw_hud_chip(painter, QRectF(BOARD_X + 422, chip_y, 148, 52), "TERBAIK", str(self.high_score), AMBER)
        draw_hud_chip(painter, QRectF(BOARD_X + 584, chip_y, 128, 52), "LEVEL", str(self.level), EMERALD)
        speed_pct = int(round((0.148 / self.move_interval) * 100))
        draw_hud_chip(painter, QRectF(BOARD_X + 726, chip_y, 134, 52), "KECEPATAN", f"{speed_pct}%", MAGENTA)
        draw_hud_chip(painter, QRectF(BOARD_X + 874, chip_y, 134, 52), "PANJANG", str(len(self.snake)), CYAN)

    def _draw_board(self, painter: QPainter) -> None:
        board_rect = QRectF(BOARD_X, BOARD_Y, BOARD_W, BOARD_H)
        board_bg = QLinearGradient(board_rect.topLeft(), board_rect.bottomRight())
        board_bg.setColorAt(0.0, QColor(9, 13, 28, 240))
        board_bg.setColorAt(1.0, QColor(6, 8, 19, 245))
        painter.setBrush(board_bg)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(board_rect, 12.0, 12.0)

        # Garis grid tipis agar gerak antar kotak mudah dibaca
        painter.setPen(QPen(QColor(0, 240, 255, 18), 1.0))
        for c in range(1, GRID_COLS):
            x = BOARD_X + c * CELL_SIZE
            painter.drawLine(QPointF(x, BOARD_Y + 4), QPointF(x, BOARD_Y + BOARD_H - 4))
        for r in range(1, GRID_ROWS):
            y = BOARD_Y + r * CELL_SIZE
            painter.drawLine(QPointF(BOARD_X + 4, y), QPointF(BOARD_X + BOARD_W - 4, y))

        draw_glow_rect(painter, board_rect, CYAN, radius=12.0, glow_layers=2, pen_width=2.0)

    def _draw_obstacles(self, painter: QPainter) -> None:
        flash = self.obstacle_flash > 0 and int(self.elapsed * 16) % 2 == 0
        for cx, cy in self.obstacles:
            rect = QRectF(
                BOARD_X + cx * CELL_SIZE + 3,
                BOARD_Y + cy * CELL_SIZE + 3,
                CELL_SIZE - 6,
                CELL_SIZE - 6,
            )
            fill = QColor(140, 28, 86, 220) if flash else QColor(52, 18, 52, 235)
            border = TEXT_PRIMARY if flash else MAGENTA
            painter.setBrush(fill)
            painter.setPen(QPen(border, 2.0))
            painter.drawRoundedRect(rect, 7.0, 7.0)
            # Garis silang diagonal tipis sebagai identitas blok rintangan
            painter.setPen(QPen(color_with_alpha(MAGENTA, 110), 1.4))
            painter.drawLine(rect.topLeft() + QPointF(6, 6), rect.bottomRight() - QPointF(6, 6))
            painter.drawLine(rect.topRight() + QPointF(-6, 6), rect.bottomLeft() + QPointF(6, -6))

    def _draw_foods(self, painter: QPainter) -> None:
        # Makanan biasa (+10)
        fpos = self._cell_center(self.food)
        pulse = 1.0 + 0.14 * math.sin(self.elapsed * 6.0)
        draw_glow_circle(painter, fpos, 8.5 * pulse, CYAN, core_color=TEXT_PRIMARY)
        diamond = QPolygonF([
            QPointF(fpos.x(), fpos.y() - 9.5 * pulse),
            QPointF(fpos.x() + 9.5 * pulse, fpos.y()),
            QPointF(fpos.x(), fpos.y() + 9.5 * pulse),
            QPointF(fpos.x() - 9.5 * pulse, fpos.y()),
        ])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(EMERALD)
        painter.drawPolygon(diamond)

        # Makanan bonus berbatas waktu (+50)
        if self.bonus_food is not None:
            bpos = self._cell_center(self.bonus_food)
            ratio = max(0.0, self.bonus_timer / self.bonus_duration)
            blink = 1.0 if ratio > 0.3 or int(self.elapsed * 12) % 2 == 0 else 0.45
            draw_glow_circle(painter, bpos, 10.5 * (0.9 + 0.2 * math.sin(self.elapsed * 8.0)), AMBER)

            # Cincin hitung mundur
            ring_rect = QRectF(bpos.x() - 16, bpos.y() - 16, 32, 32)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color_with_alpha(AMBER, int(220 * blink)), 2.5))
            painter.drawArc(ring_rect, 90 * 16, int(-ratio * 360 * 16))

            # Bintang 4 sudut di tengah
            r_outer = 10.5 * blink
            r_inner = 4.2 * blink
            star = QPolygonF()
            for i in range(8):
                ang = -math.pi / 2 + i * (math.pi / 4) + self.elapsed * 2.4
                rad = r_outer if i % 2 == 0 else r_inner
                star.append(QPointF(bpos.x() + math.cos(ang) * rad, bpos.y() + math.sin(ang) * rad))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#FFF3B0"))
            painter.drawPolygon(star)

    def _draw_snake(self, painter: QPainter) -> None:
        """Menggambar ular dengan interpolasi mulus antar kotak, gradien warna, dan mata."""
        t = max(0.0, min(1.0, self.move_progress)) if self.state == "playing" else 1.0
        pts: list[QPointF] = []
        for i, cur in enumerate(self.snake):
            prev = self.prev_snake[i] if i < len(self.prev_snake) else cur
            ix = lerp(prev[0], cur[0], t)
            iy = lerp(prev[1], cur[1], t)
            pts.append(QPointF(BOARD_X + (ix + 0.5) * CELL_SIZE, BOARD_Y + (iy + 0.5) * CELL_SIZE))

        if not pts:
            return

        # Jalur glow dan badan penghubung agar ular terlihat mulus menyatu
        n = len(pts)
        if n >= 2:
            path = QPainterPath(pts[0])
            for p in pts[1:]:
                path.lineTo(p)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color_with_alpha(CYAN, 42), 30.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(path)
            for i in range(n - 2, -1, -1):
                ratio = 1.0 - (i / max(1, n - 1))
                seg_color = lerp_color(MAGENTA, CYAN, ratio)
                width = 18.0 + ratio * 8.0
                painter.setPen(QPen(seg_color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(pts[i + 1], pts[i])

        # Segmen badan bergradien dari ekor (magenta) ke kepala (cyan)
        for i in range(n - 1, -1, -1):
            ratio = 1.0 - (i / max(1, n - 1))
            seg_color = lerp_color(MAGENTA, CYAN, ratio)
            radius = 9.0 + ratio * 4.5
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(seg_color)
            painter.drawEllipse(pts[i], radius, radius)
            if i == 0:
                painter.setBrush(color_with_alpha(TEXT_PRIMARY, 160))
                painter.drawEllipse(pts[i] + QPointF(-2, -2), radius * 0.45, radius * 0.45)

        # Mata di kepala menghadap arah gerak
        head = pts[0]
        dx, dy = self.direction
        perp_x, perp_y = -dy, dx
        eye_offset_f = 5.5
        eye_offset_s = 5.2
        left_eye = QPointF(head.x() + dx * eye_offset_f + perp_x * eye_offset_s, head.y() + dy * eye_offset_f + perp_y * eye_offset_s)
        right_eye = QPointF(head.x() + dx * eye_offset_f - perp_x * eye_offset_s, head.y() + dy * eye_offset_f - perp_y * eye_offset_s)
        painter.setBrush(TEXT_PRIMARY)
        painter.drawEllipse(left_eye, 3.6, 3.6)
        painter.drawEllipse(right_eye, 3.6, 3.6)
        painter.setBrush(QColor("#060812"))
        painter.drawEllipse(left_eye + QPointF(dx * 1.1, dy * 1.1), 1.9, 1.9)
        painter.drawEllipse(right_eye + QPointF(dx * 1.1, dy * 1.1), 1.9, 1.9)
