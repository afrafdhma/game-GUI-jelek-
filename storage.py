"""Penyimpanan skor tertinggi dan preferensi aplikasi dalam file JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class Storage:
    """Mengelola high score dan pengaturan audio secara aman."""

    DEFAULT_DATA: dict[str, Any] = {
        "high_scores": {
            "snake": 0,
            "maze": 0,
        },
        "sound_enabled": True,
    }

    def __init__(self, filename: str = "highscores.json") -> None:
        self.path: Path = Path(__file__).resolve().parent / filename
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        """Membaca data JSON; kembali ke nilai default bila file belum ada/rusak."""
        data: dict[str, Any] = {
            "high_scores": dict(self.DEFAULT_DATA["high_scores"]),
            "sound_enabled": bool(self.DEFAULT_DATA["sound_enabled"]),
        }
        if not self.path.exists():
            return data
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                scores = raw.get("high_scores")
                if isinstance(scores, dict):
                    for key in ("snake", "maze"):
                        val = scores.get(key, 0)
                        if isinstance(val, (int, float)) and val >= 0:
                            data["high_scores"][key] = int(val)
                if isinstance(raw.get("sound_enabled"), bool):
                    data["sound_enabled"] = raw["sound_enabled"]
        except (OSError, json.JSONDecodeError, ValueError):
            pass
        return data

    def save(self) -> None:
        """Menyimpan data ke file JSON tanpa menghentikan game bila gagal."""
        try:
            self.path.write_text(
                json.dumps(self._data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass

    def get_high_score(self, game_key: str) -> int:
        """Mengembalikan skor tertinggi untuk game tertentu."""
        return int(self._data.get("high_scores", {}).get(game_key, 0))

    def update_high_score(self, game_key: str, score: int) -> bool:
        """Memperbarui high score bila skor baru lebih besar. Return True jika rekor baru."""
        scores = self._data.setdefault("high_scores", {})
        current = int(scores.get(game_key, 0))
        if score > current:
            scores[game_key] = int(score)
            self.save()
            return True
        return False

    def is_sound_enabled(self) -> bool:
        """Mengembalikan status efek suara."""
        return bool(self._data.get("sound_enabled", True))

    def set_sound_enabled(self, enabled: bool) -> None:
        """Mengubah dan menyimpan status efek suara."""
        self._data["sound_enabled"] = bool(enabled)
        self.save()
