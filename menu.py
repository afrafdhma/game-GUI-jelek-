"""Layar menu utama Neon Arcade dengan dua kartu game beranimasi."""

from __future__ import annotations

import math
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
    color_with_alpha,
    draw_background,
    draw_glow_circle,
    draw_glow_rect,
    draw_glow_text,
    lerp,
    make_font,
)
from storage import Storage


class MenuScene:
    """Menu utama dengan 2 kartu game, pratinjau hidup, dan high score."""

    def __init__(
        self,
        storage: Storage,
        on_start_game: Callable[[str], None],
        on_toggle_sound: Callable[[], None],
        on_toggle_fullscreen: Callable[[], None],
    ) -> None:
        self.storage = storage
        self.on_start_game = on_start_game
        self.on_toggle_sound = on_toggle_sound
        self.on_toggle_fullscreen = on_toggle_fullscreen

        self.elapsed: float = 0.0
        self.selected_index: int = 0
        self.hover_card: int = -1
        self.hover_sound: bool = False
        self.hover_fs: bool = False
        self.card_anim: list[float] = [0.0, 0.0]

        self.card_rects: list[QRectF] = [
            QRectF(150, 212, 460, 392),
            QRectF(670, 212, 460, 392),
        ]
        self.play_btn_rects: list[QRectF] = [
            QRectF(186, 526, 388, 50),
            QRectF(706, 526, 388, 50),
        ]
        self.sound_btn_rect = QRectF(LOGICAL_WIDTH - 246, 32, 102, 36)
        self.fs_btn_rect = QRectF(LOGICAL_WIDTH - 134, 32, 98, 36)

    def update(self, dt: float) -> None:
        """Memperbarui animasi hover/fokus kartu."""
        self.elapsed += dt
        for i in range(2):
            target = 1.0 if (self.hover_card == i or self.selected_index == i) else 0.0
            self.card_anim[i] = lerp(self.card_anim[i], target, min(1.0, dt * 10.0))

    def handle_key(self, key: Qt.Key) -> None:
        """Navigasi keyboard pada menu utama."""
        if key in (Qt.Key.Key_Left, Qt.Key.Key_A):
            self.selected_index = 0
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_D, Qt.Key.Key_Tab):
            self.selected_index = (self.selected_index + 1) % 2
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.on_start_game("snake" if self.selected_index == 0 else "maze")
        elif key == Qt.Key.Key_M:
            self.on_toggle_sound()
        elif key == Qt.Key.Key_F11:
            self.on_toggle_fullscreen()

    def handle_mouse_move(self, pos: QPointF) -> None:
        """Melacak kursor di atas kartu dan tombol sudut."""
        self.hover_sound = self.sound_btn_rect.contains(pos)
        self.hover_fs = self.fs_btn_rect.contains(pos)
        self.hover_card = -1
        for i, rect in enumerate(self.card_rects):
            if rect.contains(pos):
                self.hover_card = i
                self.selected_index = i
                break

    def handle_mouse_press(self, pos: QPointF) -> None:
        """Menangani klik mouse pada kartu game atau tombol utilitas."""
        if self.sound_btn_rect.contains(pos):
            self.on_toggle_sound()
            return
        if self.fs_btn_rect.contains(pos):
            self.on_toggle_fullscreen()
            return
        for i, rect in enumerate(self.card_rects):
            if rect.contains(pos):
                self.selected_index = i
                self.on_start_game("snake" if i == 0 else "maze")
                return

    def draw(self, painter: QPainter, is_fullscreen: bool = False) -> None:
        """Menggambar seluruh layar menu utama."""
        draw_background(painter, self.elapsed, CYAN)

        # Tombol utilitas sudut kanan atas
        sound_label = "SUARA: ON" if self.storage.is_sound_enabled() else "SUARA: OFF"
        sound_color = EMERALD if self.storage.is_sound_enabled() else TEXT_MUTED
        self._draw_top_btn(painter, self.sound_btn_rect, sound_label, sound_color, self.hover_sound)
        self._draw_top_btn(
            painter,
            self.fs_btn_rect,
            "WINDOW" if is_fullscreen else "FULL F11",
            CYAN,
            self.hover_fs,
        )

        # Judul utama
        draw_glow_text(
            painter,
            QRectF(0, 56, LOGICAL_WIDTH, 76),
            "NEON ARCADE",
            make_font(62, bold=True),
            TEXT_PRIMARY,
            CYAN,
        )
        painter.setFont(make_font(17))
        painter.setPen(TEXT_MUTED)
        painter.drawText(
            QRectF(0, 132, LOGICAL_WIDTH, 32),
            Qt.AlignmentFlag.AlignCenter,
            "Pilih permainan dan kejar skor tertinggimu",
        )

        # Dua kartu game
        self._draw_game_card(
            painter,
            0,
            "NEON SNAKE",
            "Meluncur mulus, kejar makanan bonus,\ndan hindari rintangan mulai level 3.",
            CYAN,
            self.storage.get_high_score("snake"),
        )
        self._draw_game_card(
            painter,
            1,
            "CRYSTAL MAZE",
            "Kumpulkan seluruh kristal di 3 labirin\nsambil menghindari 3 drone penjaga.",
            MAGENTA,
            self.storage.get_high_score("maze"),
        )

        # Bar petunjuk kontrol bawah
        hints = [
            ("← → / WASD", "Pilih"),
            ("ENTER", "Mainkan"),
            ("P", "Pause"),
            ("R", "Restart"),
            ("ESC", "Menu"),
            ("F11", "Fullscreen"),
        ]
        total_w = 880.0
        start_x = (LOGICAL_WIDTH - total_w) / 2
        y = 650.0
        step = total_w / len(hints)
        for i, (key_txt, desc_txt) in enumerate(hints):
            cx = start_x + i * step
            key_rect = QRectF(cx, y, 96 if len(key_txt) > 5 else (62 if len(key_txt) > 3 else 42), 26)
            painter.setBrush(QColor(22, 28, 52, 220))
            painter.setPen(QPen(color_with_alpha(CYAN, 110), 1.0))
            painter.drawRoundedRect(key_rect, 6.0, 6.0)
            painter.setFont(make_font(11, bold=True))
            painter.setPen(TEXT_PRIMARY)
            painter.drawText(key_rect, Qt.AlignmentFlag.AlignCenter, key_txt)

            painter.setFont(make_font(13))
            painter.setPen(TEXT_MUTED)
            painter.drawText(
                QRectF(key_rect.right() + 8, y, 80, 26),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                desc_txt,
            )

    def _draw_top_btn(
        self,
        painter: QPainter,
        rect: QRectF,
        label: str,
        accent: QColor,
        hovered: bool,
    ) -> None:
        painter.save()
        bg = color_with_alpha(accent, 52 if hovered else 24)
        painter.setBrush(bg)
        painter.setPen(QPen(color_with_alpha(accent, 210 if hovered else 120), 1.4))
        painter.drawRoundedRect(rect, 8.0, 8.0)
        painter.setFont(make_font(12, bold=True))
        painter.setPen(TEXT_PRIMARY if hovered else color_with_alpha(TEXT_PRIMARY, 220))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()

    def _draw_game_card(
        self,
        painter: QPainter,
        idx: int,
        title: str,
        desc: str,
        accent: QColor,
        high_score: int,
    ) -> None:
        anim = self.card_anim[idx]
        lift = -8.0 * anim
        rect = self.card_rects[idx].translated(0, lift)
        btn = self.play_btn_rects[idx].translated(0, lift)

        painter.save()
        # Latar kartu
        grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        grad.setColorAt(0.0, QColor(18, 22, 46, 236))
        grad.setColorAt(1.0, QColor(10, 12, 26, 242))
        painter.setBrush(grad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, 18.0, 18.0)

        border_color = color_with_alpha(accent, int(95 + 150 * anim))
        if anim > 0.08:
            draw_glow_rect(painter, rect, border_color, radius=18.0, glow_layers=2, pen_width=2.0)
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(border_color, 1.5))
            painter.drawRoundedRect(rect, 18.0, 18.0)

        # Area pratinjau animasi di dalam kartu
        preview = QRectF(rect.left() + 28, rect.top() + 26, rect.width() - 56, 174)
        painter.setBrush(QColor(6, 8, 18, 235))
        painter.setPen(QPen(color_with_alpha(accent, 75), 1.2))
        painter.drawRoundedRect(preview, 12.0, 12.0)

        painter.save()
        painter.setClipRect(preview.adjusted(2, 2, -2, -2))
        if idx == 0:
            self._draw_snake_preview(painter, preview)
        else:
            self._draw_maze_preview(painter, preview)
        painter.restore()

        # Skor tertinggi di kanan atas kartu
        score_rect = QRectF(rect.right() - 154, rect.top() + 216, 122, 28)
        painter.setBrush(color_with_alpha(AMBER, 28))
        painter.setPen(QPen(color_with_alpha(AMBER, 130), 1.1))
        painter.drawRoundedRect(score_rect, 7.0, 7.0)
        painter.setFont(make_font(12, bold=True))
        painter.setPen(AMBER)
        painter.drawText(score_rect, Qt.AlignmentFlag.AlignCenter, f"BEST  {high_score}")

        # Judul game
        painter.setFont(make_font(26, bold=True))
        painter.setPen(TEXT_PRIMARY)
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 214, 260, 34),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            title,
        )

        # Deskripsi singkat
        painter.setFont(make_font(14))
        painter.setPen(TEXT_MUTED)
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 256, rect.width() - 68, 46),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
            desc,
        )

        # Tombol MAIN beranimasi
        btn_grad = QLinearGradient(btn.topLeft(), btn.topRight())
        btn_grad.setColorAt(0.0, color_with_alpha(accent, int(145 + 85 * anim)))
        btn_grad.setColorAt(1.0, color_with_alpha(accent.darker(120), int(130 + 90 * anim)))
        painter.setBrush(btn_grad)
        painter.setPen(QPen(color_with_alpha(TEXT_PRIMARY, int(90 + 130 * anim)), 1.5))
        painter.drawRoundedRect(btn, 11.0, 11.0)
        painter.setFont(make_font(17, bold=True))
        painter.setPen(QColor("#060812") if anim > 0.35 else TEXT_PRIMARY)
        painter.drawText(btn, Qt.AlignmentFlag.AlignCenter, f"MAIN {title}")
        painter.restore()

    def _draw_snake_preview(self, painter: QPainter, rect: QRectF) -> None:
        """Animasi mini ular neon di kartu pertama."""
        t = self.elapsed
        # Grid halus
        painter.setPen(QPen(QColor(0, 240, 255, 22), 1.0))
        step = 28.0
        x = rect.left() + step
        while x < rect.right():
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            x += step
        y = rect.top() + step
        while y < rect.bottom():
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            y += step

        # Ular bergelombang
        points: list[QPointF] = []
        for i in range(11):
            px = rect.left() + 58 + i * 24 + math.sin(t * 1.4) * 14
            py = rect.center().y() + math.sin(t * 3.1 + i * 0.55) * 32
            points.append(QPointF(px, py))

        for i, p in enumerate(points):
            ratio = i / max(1, len(points) - 1)
            col = QColor(
                int(lerp(MAGENTA.red(), CYAN.red(), ratio)),
                int(lerp(MAGENTA.green(), CYAN.green(), ratio)),
                int(lerp(MAGENTA.blue(), CYAN.blue(), ratio)),
            )
            r = 8.0 + ratio * 5.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color_with_alpha(col, 60))
            painter.drawEllipse(p, r + 5, r + 5)
            painter.setBrush(col)
            painter.drawEllipse(p, r, r)

        head = points[-1]
        painter.setBrush(QColor("#060914"))
        painter.drawEllipse(QPointF(head.x() + 4, head.y() - 4), 2.5, 2.5)
        painter.drawEllipse(QPointF(head.x() + 4, head.y() + 4), 2.5, 2.5)

        # Makanan bonus berkilau
        fx = rect.right() - 56
        fy = rect.center().y() + math.cos(t * 2.3) * 20
        draw_glow_circle(painter, QPointF(fx, fy), 8.0 + math.sin(t * 5) * 1.2, AMBER)

    def _draw_maze_preview(self, painter: QPainter, rect: QRectF) -> None:
        """Animasi mini robot, kristal, dan drone di kartu kedua."""
        t = self.elapsed
        wall_pen = QPen(color_with_alpha(CYAN, 150), 3.0)
        painter.setPen(wall_pen)
        cx, cy = rect.center().x(), rect.center().y()
        painter.drawRoundedRect(QRectF(rect.left() + 26, rect.top() + 22, rect.width() - 52, rect.height() - 44), 8, 8)
        painter.drawLine(QPointF(cx - 84, rect.top() + 24), QPointF(cx - 84, cy - 12))
        painter.drawLine(QPointF(cx + 84, rect.bottom() - 24), QPointF(cx + 84, cy + 12))
        painter.drawLine(QPointF(cx - 36, cy + 36), QPointF(cx + 36, cy + 36))

        # Kristal berkilau
        for kx, ky in ((cx - 126, cy - 30), (cx, cy - 34), (cx + 126, cy - 26)):
            pulse = 1.0 + 0.14 * math.sin(t * 4.0 + kx * 0.05)
            diamond = QPolygonF([
                QPointF(kx, ky - 11 * pulse),
                QPointF(kx + 8 * pulse, ky),
                QPointF(kx, ky + 11 * pulse),
                QPointF(kx - 8 * pulse, ky),
            ])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color_with_alpha(CYAN, 70))
            painter.drawEllipse(QPointF(kx, ky), 16 * pulse, 16 * pulse)
            painter.setBrush(EMERALD if kx == cx else CYAN)
            painter.drawPolygon(diamond)

        # Robot bergerak pelan
        rx = cx - 40 + math.sin(t * 1.5) * 44
        ry = cy + 6
        painter.setBrush(CYAN)
        painter.drawRoundedRect(QRectF(rx - 13, ry - 12, 26, 24), 7, 7)
        painter.setBrush(QColor("#0A1024"))
        painter.drawRoundedRect(QRectF(rx - 8, ry - 6, 16, 9), 3, 3)
        painter.setBrush(TEXT_PRIMARY)
        painter.drawEllipse(QPointF(rx - 3.5, ry - 1.5), 2.1, 2.1)
        painter.drawEllipse(QPointF(rx + 3.5, ry - 1.5), 2.1, 2.1)

        # Drone penjaga mengejar
        dx = cx + 110 + math.cos(t * 1.9) * 32
        dy = cy + 28 + math.sin(t * 2.5) * 16
        draw_glow_circle(painter, QPointF(dx, dy), 9.0, CRIMSON)
        painter.setBrush(CRIMSON)
        painter.drawEllipse(QPointF(dx, dy), 10.0, 10.0)
        painter.setBrush(TEXT_PRIMARY)
        painter.drawEllipse(QPointF(dx, dy), 3.2, 3.2)
