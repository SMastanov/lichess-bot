"""Settings, read from environment variables so no secret lives in the code."""

import os
import shutil
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    token: str
    stockfish_path: str
    skill_level: int = 10  # 0 (weakest) to 20 (strongest)
    accept_rated: bool = False
    max_games: int = 1
    max_move_time: float = 1.0  # seconds

    @classmethod
    def from_env(cls) -> "Config":
        token = os.getenv("LICHESS_TOKEN", "").strip()
        if not token:
            raise SystemExit("LICHESS_TOKEN is not set. Copy .env.example to .env and fill it in.")

        path = os.getenv("STOCKFISH_PATH") or shutil.which("stockfish")
        if not path or not os.path.exists(path):
            raise SystemExit("Stockfish not found. Install it or set STOCKFISH_PATH.")

        skill = int(os.getenv("SKILL_LEVEL", "10"))
        if not 0 <= skill <= 20:
            raise SystemExit("SKILL_LEVEL must be between 0 and 20.")

        move_time = float(os.getenv("MAX_MOVE_TIME", "1.0"))
        if move_time <= 0:
            raise SystemExit("MAX_MOVE_TIME must be greater than 0.")

        return cls(
            token=token,
            stockfish_path=path,
            skill_level=skill,
            accept_rated=os.getenv("ACCEPT_RATED", "false").lower() == "true",
            max_games=max(1, int(os.getenv("MAX_GAMES", "1"))),
            max_move_time=move_time,
        )
