"""Tema warna neon, efek partikel, teks melayang, utilitas QPainter, dan audio opsional."""

from __future__ import annotations

import math
import os
import random
import struct
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from PyQt6.QtCore import QPointF, QRectF, Qt, QUrl
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)

# Resolusi logis 16:9 HD
LOGICAL_WIDTH = 1280
LOGICAL_HEIGHT = 720

# Palet warna neon gelap yang konsisten
BG_DEEP = QColor("#060711")
BG_MID = QColor("#0D1022")
BG_PANEL = QColor(12, 16, 34, 232)

CYAN = QColor("#00F0FF")
MAGENTA = QColor("#FF2A85")
AMBER = QColor("#FFB800")
EMERALD = QColor("#00F59B")
CRIMSON = QColor("#FF3B5C")
VIOLET = QColor("#7B5CFF")

TEXT_PRIMARY = QColor("#EEF5FF")
TEXT_MUTED = QColor("#8D9BBF")
BORDER_SUBTLE = QColor(120, 150, 210, 58)


def color_with_alpha(color: QColor, alpha: int) -> QColor:
    """Mengembalikan salinan QColor dengan nilai alpha (0-255)."""
    c = QColor(color)
    c.setAlpha(max(0, min(255, int(alpha))))
    return c


def lerp(a: float, b: float, t: float) -> float:
    """Interpolasi linear sederhana."""
    return a + (b - a) * t


def lerp_color(a: QColor, b: QColor, t: float) -> QColor:
    """Interpolasi linear antara dua warna."""
    t = max(0.0, min(1.0, t))
    return QColor(
        int(lerp(a.red(), b.red(), t)),
        int(lerp(a.green(), b.green(), t)),
        int(lerp(a.blue(), b.blue(), t)),
        int(lerp(a.alpha(), b.alpha(), t)),
    )


def make_font(size: int, bold: bool = False, family: str = "Segoe UI") -> QFont:
    """Membuat QFont dengan ukuran pixel agar konsisten di layar High-DPI."""
    font = QFont(family)
    font.setPixelSize(size)
    font.setBold(bold)
    return font


def draw_background(painter: QPainter, elapsed: float, accent: QColor = CYAN) -> None:
    """Menggambar latar gelap bergradien dengan vignette dan aura neon lembut."""
    bg = QLinearGradient(0, 0, 0, LOGICAL_HEIGHT)
    bg.setColorAt(0.0, QColor("#05060F"))
    bg.setColorAt(0.55, QColor("#0A0D1E"))
    bg.setColorAt(1.0, QColor("#060712"))
    painter.fillRect(0, 0, LOGICAL_WIDTH, LOGICAL_HEIGHT, bg)

    # Aura cahaya lembut di sudut agar suasana arcade terasa hidup
    pulse = 0.85 + 0.15 * math.sin(elapsed * 0.9)
    glow_left = QRadialGradient(180, 140, 440)
    glow_left.setColorAt(0.0, color_with_alpha(accent, int(34 * pulse)))
    glow_left.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.fillRect(0, 0, LOGICAL_WIDTH, LOGICAL_HEIGHT, glow_left)

    glow_right = QRadialGradient(LOGICAL_WIDTH - 190, LOGICAL_HEIGHT - 120, 460)
    glow_right.setColorAt(0.0, color_with_alpha(MAGENTA, int(26 * pulse)))
    glow_right.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.fillRect(0, 0, LOGICAL_WIDTH, LOGICAL_HEIGHT, glow_right)


def draw_glow_rect(
    painter: QPainter,
    rect: QRectF,
    color: QColor,
    radius: float = 10.0,
    glow_layers: int = 3,
    pen_width: float = 2.0,
) -> None:
    """Menggambar outline persegi panjang dengan efek glow berlapis."""
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for i in range(glow_layers, 0, -1):
        alpha = int(28 + (glow_layers - i + 1) * 18)
        painter.setPen(QPen(color_with_alpha(color, alpha), pen_width + i * 3.5))
        painter.drawRoundedRect(rect, radius, radius)
    painter.setPen(QPen(color, pen_width))
    painter.drawRoundedRect(rect, radius, radius)
    painter.restore()


def draw_glow_circle(
    painter: QPainter,
    center: QPointF,
    radius: float,
    color: QColor,
    core_color: QColor | None = None,
) -> None:
    """Menggambar lingkaran bercahaya dengan gradien radial."""
    grad = QRadialGradient(center, radius * 2.2)
    grad.setColorAt(0.0, core_color if core_color else TEXT_PRIMARY)
    grad.setColorAt(0.32, color)
    grad.setColorAt(0.62, color_with_alpha(color, 72))
    grad.setColorAt(1.0, color_with_alpha(color, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(grad)
    painter.drawEllipse(center, radius * 2.2, radius * 2.2)


def draw_glow_text(
    painter: QPainter,
    rect: QRectF,
    text: str,
    font: QFont,
    color: QColor,
    glow_color: QColor | None = None,
    flags: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignCenter,
) -> None:
    """Menggambar teks dengan bayangan halo neon tipis."""
    halo = glow_color if glow_color is not None else color
    painter.save()
    painter.setFont(font)
    for offset, alpha in ((2.5, 42), (1.2, 85)):
        painter.setPen(color_with_alpha(halo, alpha))
        painter.drawText(rect.translated(0, offset), flags, text)
        painter.drawText(rect.translated(0, -offset), flags, text)
    painter.setPen(color)
    painter.drawText(rect, flags, text)
    painter.restore()


def draw_hud_chip(
    painter: QPainter,
    rect: QRectF,
    label: str,
    value: str,
    accent: QColor,
) -> None:
    """Menggambar kotak informasi kecil (SKOR, LEVEL, TERBAIK, dll.)."""
    painter.save()
    painter.setBrush(QColor(14, 18, 36, 200))
    painter.setPen(QPen(color_with_alpha(accent, 110), 1.4))
    painter.drawRoundedRect(rect, 9.0, 9.0)

    painter.setFont(make_font(11, bold=True))
    painter.setPen(TEXT_MUTED)
    painter.drawText(
        QRectF(rect.left() + 12, rect.top() + 5, rect.width() - 24, 16),
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        label,
    )

    painter.setFont(make_font(20, bold=True))
    painter.setPen(TEXT_PRIMARY)
    painter.drawText(
        QRectF(rect.left() + 12, rect.top() + 20, rect.width() - 24, rect.height() - 24),
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        value,
    )
    painter.restore()


def draw_overlay_panel(
    painter: QPainter,
    title: str,
    subtitle: str,
    accent: QColor,
    stats: Sequence[tuple[str, str]],
    actions: Sequence[tuple[str, str]],
) -> None:
    """Menggambar modal overlay untuk pause, game over, atau menang."""
    painter.save()
    painter.fillRect(0, 0, LOGICAL_WIDTH, LOGICAL_HEIGHT, QColor(4, 5, 13, 188))

    panel_w, panel_h = 520.0, 320.0 + (28.0 if stats else 0.0)
    panel = QRectF(
        (LOGICAL_WIDTH - panel_w) / 2,
        (LOGICAL_HEIGHT - panel_h) / 2,
        panel_w,
        panel_h,
    )

    panel_bg = QLinearGradient(panel.topLeft(), panel.bottomLeft())
    panel_bg.setColorAt(0.0, QColor(18, 22, 46, 245))
    panel_bg.setColorAt(1.0, QColor(10, 13, 28, 248))
    painter.setBrush(panel_bg)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(panel, 18.0, 18.0)
    draw_glow_rect(painter, panel, accent, radius=18.0, glow_layers=2, pen_width=2.0)

    draw_glow_text(
        painter,
        QRectF(panel.left() + 24, panel.top() + 28, panel.width() - 48, 56),
        title,
        make_font(40, bold=True),
        TEXT_PRIMARY,
        accent,
    )

    painter.setFont(make_font(15))
    painter.setPen(TEXT_MUTED)
    painter.drawText(
        QRectF(panel.left() + 30, panel.top() + 86, panel.width() - 60, 32),
        Qt.AlignmentFlag.AlignCenter,
        subtitle,
    )

    cur_y = panel.top() + 134
    if stats:
        chip_gap = 14.0
        chip_w = (panel.width() - 64 - chip_gap * (len(stats) - 1)) / len(stats)
        for idx, (lbl, val) in enumerate(stats):
            chip_rect = QRectF(panel.left() + 32 + idx * (chip_w + chip_gap), cur_y, chip_w, 60)
            painter.setBrush(QColor(10, 13, 28, 210))
            painter.setPen(QPen(color_with_alpha(accent, 90), 1.2))
            painter.drawRoundedRect(chip_rect, 10.0, 10.0)

            painter.setFont(make_font(11, bold=True))
            painter.setPen(TEXT_MUTED)
            painter.drawText(
                QRectF(chip_rect.left(), chip_rect.top() + 8, chip_rect.width(), 16),
                Qt.AlignmentFlag.AlignCenter,
                lbl,
            )
            painter.setFont(make_font(22, bold=True))
            painter.setPen(TEXT_PRIMARY)
            painter.drawText(
                QRectF(chip_rect.left(), chip_rect.top() + 24, chip_rect.width(), 30),
                Qt.AlignmentFlag.AlignCenter,
                val,
            )
        cur_y += 88

    # Daftar pintasan aksi
    row_h = 34.0
    total_h = len(actions) * row_h
    start_y = max(cur_y, panel.bottom() - total_h - 32)
    for i, (key_label, desc) in enumerate(actions):
        ry = start_y + i * row_h
        key_rect = QRectF(panel.center().x() - 150, ry, 104, 26)
        painter.setBrush(color_with_alpha(accent, 42))
        painter.setPen(QPen(color_with_alpha(accent, 150), 1.2))
        painter.drawRoundedRect(key_rect, 6.0, 6.0)
        painter.setFont(make_font(12, bold=True))
        painter.setPen(TEXT_PRIMARY)
        painter.drawText(key_rect, Qt.AlignmentFlag.AlignCenter, key_label)

        painter.setFont(make_font(14))
        painter.setPen(TEXT_PRIMARY)
        painter.drawText(
            QRectF(key_rect.right() + 14, ry, 190, 26),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            desc,
        )

    painter.restore()


@dataclass
class Star:
    x: float
    y: float
    speed: float
    radius: float
    alpha: float
    tint: QColor


class Starfield:
    """Partikel bintang latar yang bergerak pelan."""

    def __init__(self, count: int = 48) -> None:
        self._stars: list[Star] = []
        palette = (CYAN, MAGENTA, TEXT_PRIMARY, VIOLET)
        for _ in range(count):
            self._stars.append(
                Star(
                    x=random.uniform(0, LOGICAL_WIDTH),
                    y=random.uniform(0, LOGICAL_HEIGHT),
                    speed=random.uniform(8.0, 28.0),
                    radius=random.uniform(1.0, 2.5),
                    alpha=random.uniform(45, 130),
                    tint=random.choice(palette),
                )
            )

    def update(self, dt: float) -> None:
        for s in self._stars:
            s.y += s.speed * dt
            if s.y > LOGICAL_HEIGHT + 6:
                s.y = -6
                s.x = random.uniform(0, LOGICAL_WIDTH)

    def draw(self, painter: QPainter) -> None:
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        for s in self._stars:
            painter.setBrush(color_with_alpha(s.tint, int(s.alpha)))
            painter.drawEllipse(QPointF(s.x, s.y), s.radius, s.radius)
        painter.restore()


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    size: float
    color: QColor


@dataclass
class RingEffect:
    x: float
    y: float
    radius: float
    max_radius: float
    life: float
    max_life: float
    color: QColor


class ParticleSystem:
    """Sistem partikel neon dan gelombang cincin untuk umpan balik visual."""

    def __init__(self) -> None:
        self._particles: list[Particle] = []
        self._rings: list[RingEffect] = []

    def clear(self) -> None:
        self._particles.clear()
        self._rings.clear()

    def spawn_burst(
        self,
        x: float,
        y: float,
        color: QColor,
        count: int = 16,
        speed_min: float = 60.0,
        speed_max: float = 220.0,
        size: float = 3.5,
        life: float = 0.45,
    ) -> None:
        for _ in range(count):
            angle = random.uniform(0.0, math.tau)
            speed = random.uniform(speed_min, speed_max)
            max_life = life * random.uniform(0.65, 1.25)
            self._particles.append(
                Particle(
                    x=x,
                    y=y,
                    vx=math.cos(angle) * speed,
                    vy=math.sin(angle) * speed,
                    life=max_life,
                    max_life=max_life,
                    size=size * random.uniform(0.6, 1.3),
                    color=color,
                )
            )

    def spawn_ring(
        self,
        x: float,
        y: float,
        color: QColor,
        max_radius: float = 52.0,
        life: float = 0.38,
    ) -> None:
        self._rings.append(
            RingEffect(
                x=x,
                y=y,
                radius=6.0,
                max_radius=max_radius,
                life=life,
                max_life=life,
                color=color,
            )
        )

    def update(self, dt: float) -> None:
        drag = math.exp(-3.2 * dt)
        alive: list[Particle] = []
        for p in self._particles:
            p.life -= dt
            if p.life > 0:
                p.x += p.vx * dt
                p.y += p.vy * dt
                p.vx *= drag
                p.vy *= drag
                alive.append(p)
        self._particles = alive

        alive_rings: list[RingEffect] = []
        for r in self._rings:
            r.life -= dt
            if r.life > 0:
                progress = 1.0 - (r.life / r.max_life)
                r.radius = lerp(6.0, r.max_radius, 1.0 - (1.0 - progress) ** 2)
                alive_rings.append(r)
        self._rings = alive_rings

    def draw(self, painter: QPainter) -> None:
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for r in self._rings:
            ratio = max(0.0, r.life / r.max_life)
            painter.setPen(QPen(color_with_alpha(r.color, int(210 * ratio)), 2.5 * ratio + 0.8))
            painter.drawEllipse(QPointF(r.x, r.y), r.radius, r.radius)

        painter.setPen(Qt.PenStyle.NoPen)
        for p in self._particles:
            ratio = max(0.0, p.life / p.max_life)
            rad = max(0.8, p.size * ratio)
            painter.setBrush(color_with_alpha(p.color, int(255 * ratio)))
            painter.drawEllipse(QPointF(p.x, p.y), rad, rad)
        painter.restore()


@dataclass
class FloatingText:
    x: float
    y: float
    text: str
    color: QColor
    life: float
    max_life: float
    size: int


class FloatingTextSystem:
    """Menampilkan teks skor atau status singkat yang melayang ke atas."""

    def __init__(self) -> None:
        self._items: list[FloatingText] = []

    def clear(self) -> None:
        self._items.clear()

    def spawn(
        self,
        x: float,
        y: float,
        text: str,
        color: QColor,
        size: int = 18,
        life: float = 0.8,
    ) -> None:
        self._items.append(
            FloatingText(x=x, y=y, text=text, color=color, life=life, max_life=life, size=size)
        )

    def update(self, dt: float) -> None:
        alive: list[FloatingText] = []
        for item in self._items:
            item.life -= dt
            if item.life > 0:
                item.y -= 42.0 * dt
                alive.append(item)
        self._items = alive

    def draw(self, painter: QPainter) -> None:
        painter.save()
        for item in self._items:
            ratio = max(0.0, item.life / item.max_life)
            painter.setFont(make_font(item.size, bold=True))
            painter.setPen(color_with_alpha(item.color, int(255 * ratio)))
            rect = QRectF(item.x - 100, item.y - 18, 200, 36)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, item.text)
        painter.restore()


class SoundEngine:
    """Efek suara sintetik opsional menggunakan QtMultimedia; aman bila tidak tersedia."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled: bool = enabled
        self._available: bool = False
        self._effects: dict[str, object] = {}
        self._temp_dir: tempfile.TemporaryDirectory[str] | None = None
        self._init_audio()

    def _init_audio(self) -> None:
        try:
            from PyQt6.QtMultimedia import QSoundEffect
        except Exception:
            return

        try:
            self._temp_dir = tempfile.TemporaryDirectory(prefix="neon_arcade_sfx_")
            base = Path(self._temp_dir.name)
            specs: dict[str, list[tuple[float, float, float]]] = {
                "eat": [(520, 0.055, 0.25), (780, 0.075, 0.25)],
                "bonus": [(660, 0.06, 0.28), (880, 0.06, 0.28), (1180, 0.12, 0.30)],
                "crystal": [(740, 0.05, 0.24), (1040, 0.08, 0.24)],
                "shield": [(380, 0.07, 0.28), (570, 0.07, 0.28), (920, 0.14, 0.28)],
                "disable": [(440, 0.05, 0.28), (880, 0.09, 0.28)],
                "level": [(523, 0.07, 0.26), (659, 0.07, 0.26), (784, 0.11, 0.28)],
                "hurt": [(220, 0.12, 0.32), (140, 0.16, 0.28)],
                "gameover": [(310, 0.12, 0.30), (240, 0.12, 0.28), (170, 0.22, 0.30)],
                "win": [(523, 0.08, 0.28), (659, 0.08, 0.28), (784, 0.08, 0.28), (1046, 0.20, 0.32)],
                "select": [(620, 0.045, 0.18)],
            }
            for name, notes in specs.items():
                wav_path = base / f"{name}.wav"
                self._write_wav(wav_path, notes)
                sfx = QSoundEffect()
                sfx.setSource(QUrl.fromLocalFile(os.fspath(wav_path)))
                sfx.setVolume(0.55)
                self._effects[name] = sfx
            self._available = True
        except Exception:
            self._available = False
            self._effects.clear()

    @staticmethod
    def _write_wav(path: Path, notes: Sequence[tuple[float, float, float]]) -> None:
        sample_rate = 22050
        frames = bytearray()
        for freq, duration, amp in notes:
            total = int(sample_rate * duration)
            for i in range(total):
                t = i / sample_rate
                env = min(1.0, i / max(1, total * 0.12)) * max(0.0, 1.0 - (i / total))
                sample = math.sin(math.tau * freq * t) * amp * env
                frames += struct.pack("<h", int(max(-1.0, min(1.0, sample)) * 32767))
        with wave.open(os.fspath(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(bytes(frames))

    def play(self, name: str) -> None:
        """Memutar efek suara bila tersedia dan sedang aktif."""
        if not self.enabled or not self._available:
            return
        sfx = self._effects.get(name)
        if sfx is not None:
            try:
                sfx.play()  # type: ignore[attr-defined]
            except Exception:
                pass

    def cleanup(self) -> None:
        """Membersihkan file suara sementara saat aplikasi ditutup."""
        self._effects.clear()
        if self._temp_dir is not None:
            try:
                self._temp_dir.cleanup()
            except Exception:
                pass
            self._temp_dir = None
