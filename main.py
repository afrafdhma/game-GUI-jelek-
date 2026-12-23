"""Titik masuk aplikasi Neon Arcade (PyQt6, 1280x720, High-DPI, 60 FPS)."""

from __future__ import annotations

import sys
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter
from PyQt6.QtWidgets import QApplication, QMainWindow, QWidget

from effects import LOGICAL_HEIGHT, LOGICAL_WIDTH, SoundEngine, Starfield
from maze import CrystalMazeGame
from menu import MenuScene
from snake import SnakeGame
from storage import Storage


class ArcadeCanvas(QWidget):
    """Canvas utama yang menjaga rasio 16:9 dan menjalankan game loop QTimer + delta time."""

    def __init__(self, parent: QMainWindow) -> None:
        super().__init__(parent)
        self._window = parent
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(640, 360)

        self.storage = Storage()
        self.sound = SoundEngine(enabled=self.storage.is_sound_enabled())
        self.starfield = Starfield(count=56)

        self.menu = MenuScene(
            storage=self.storage,
            on_start_game=self.start_game,
            on_toggle_sound=self.toggle_sound,
            on_toggle_fullscreen=self.toggle_fullscreen,
        )
        self.snake_game = SnakeGame(
            storage=self.storage,
            sound=self.sound,
            on_return_menu=self.return_to_menu,
        )
        self.maze_game = CrystalMazeGame(
            storage=self.storage,
            sound=self.sound,
            on_return_menu=self.return_to_menu,
        )

        self.active_scene: str = "menu"  # menu | snake | maze
        self._scale: float = 1.0
        self._offset_x: float = 0.0
        self._offset_y: float = 0.0

        self._last_time: float = time.perf_counter()
        self._timer = QTimer(self)
        self._timer.setInterval(16)  # target ~60 FPS
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def start_game(self, game_key: str) -> None:
        """Berpindah dari menu ke game yang dipilih."""
        self.sound.play("select")
        if game_key == "snake":
            self.snake_game.reset()
            self.active_scene = "snake"
        elif game_key == "maze":
            self.maze_game.reset()
            self.active_scene = "maze"
        self.setFocus()

    def return_to_menu(self) -> None:
        """Kembali ke menu utama dengan high score terbaru."""
        self.active_scene = "menu"
        self.setFocus()

    def toggle_sound(self) -> None:
        """Mengaktifkan atau mematikan efek suara."""
        new_state = not self.storage.is_sound_enabled()
        self.storage.set_sound_enabled(new_state)
        self.sound.enabled = new_state
        if new_state:
            self.sound.play("select")

    def toggle_fullscreen(self) -> None:
        """Berpindah antara mode jendela dan fullscreen."""
        if self._window.isFullScreen():
            self._window.showNormal()
        else:
            self._window.showFullScreen()

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(0.05, max(0.0, now - self._last_time))
        self._last_time = now

        self.starfield.update(dt)
        if self.active_scene == "menu":
            self.menu.update(dt)
        elif self.active_scene == "snake":
            self.snake_game.update(dt)
        elif self.active_scene == "maze":
            self.maze_game.update(dt)

        self.update()

    def _update_viewport(self) -> None:
        w = max(1, self.width())
        h = max(1, self.height())
        self._scale = min(w / LOGICAL_WIDTH, h / LOGICAL_HEIGHT)
        self._offset_x = (w - LOGICAL_WIDTH * self._scale) / 2.0
        self._offset_y = (h - LOGICAL_HEIGHT * self._scale) / 2.0

    def _to_logical(self, pos: QPointF) -> QPointF:
        self._update_viewport()
        return QPointF(
            (pos.x() - self._offset_x) / self._scale,
            (pos.y() - self._offset_y) / self._scale,
        )

    def paintEvent(self, event) -> None:  # noqa: N802
        self._update_viewport()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # Bar letterbox hitam pekat agar rasio 16:9 selalu terjaga
        painter.fillRect(self.rect(), QColor("#03040A"))

        painter.save()
        painter.translate(self._offset_x, self._offset_y)
        painter.scale(self._scale, self._scale)
        painter.setClipRect(QRectF(0, 0, LOGICAL_WIDTH, LOGICAL_HEIGHT))

        if self.active_scene == "menu":
            self.menu.draw(painter, is_fullscreen=self._window.isFullScreen())
            self.starfield.draw(painter)
        elif self.active_scene == "snake":
            self.starfield.draw(painter)
            self.snake_game.draw(painter)
        elif self.active_scene == "maze":
            self.starfield.draw(painter)
            self.maze_game.draw(painter)

        painter.restore()
        painter.end()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.isAutoRepeat():
            return
        key = Qt.Key(event.key())
        if key == Qt.Key.Key_F11:
            self.toggle_fullscreen()
            return
        if key == Qt.Key.Key_M:
            self.toggle_sound()
            return

        if self.active_scene == "menu":
            self.menu.handle_key(key)
        elif self.active_scene == "snake":
            self.snake_game.handle_key(key)
        elif self.active_scene == "maze":
            self.maze_game.handle_key(key)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self.active_scene == "menu":
            self.menu.handle_mouse_move(self._to_logical(event.position()))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.active_scene == "menu":
            self.menu.handle_mouse_press(self._to_logical(event.position()))

    def shutdown(self) -> None:
        """Menghentikan timer dan membersihkan sumber daya audio."""
        self._timer.stop()
        self.sound.cleanup()


class MainWindow(QMainWindow):
    """Jendela utama Neon Arcade berukuran HD 1280x720."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Neon Arcade")
        self.resize(LOGICAL_WIDTH, LOGICAL_HEIGHT)
        self.setMinimumSize(640, 360)
        self.setStyleSheet("background-color: #03040A;")

        self.canvas = ArcadeCanvas(self)
        self.setCentralWidget(self.canvas)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.canvas.shutdown()
        super().closeEvent(event)


def main() -> int:
    """Menjalankan aplikasi Neon Arcade."""
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("Neon Arcade")

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
