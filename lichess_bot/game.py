"""Plays one game: follows the Lichess stream and answers when it is our turn."""

import logging
from datetime import timedelta

import chess
import chess.engine

log = logging.getLogger(__name__)

RUNNING = {"created", "started"}


def seconds(value) -> float:
    """berserk returns clocks as timedelta or as raw milliseconds, depending on the event."""
    return value.total_seconds() if isinstance(value, timedelta) else value / 1000


def build_board(initial_fen: str, moves: str) -> chess.Board:
    """Rebuild the position from the full move list, so it always matches the server."""
    board = chess.Board() if initial_fen == "startpos" else chess.Board(initial_fen)
    for move in moves.split():
        board.push_uci(move)
    return board


def think_limit(state: dict, max_move_time: float) -> chess.engine.Limit:
    """Give the engine the real clocks, but never let it think longer than max_move_time."""
    if state.get("wtime") is None or state.get("btime") is None:
        return chess.engine.Limit(time=max_move_time)
    return chess.engine.Limit(
        time=max_move_time,
        white_clock=seconds(state["wtime"]),
        black_clock=seconds(state["btime"]),
        white_inc=seconds(state.get("winc", 0)),
        black_inc=seconds(state.get("binc", 0)),
    )


class Game:
    def __init__(self, client, engine, game_id: str, bot_id: str, max_move_time: float = 1.0):
        self.client = client
        self.engine = engine
        self.game_id = game_id
        self.bot_id = bot_id
        self.max_move_time = max_move_time
        self.initial_fen = "startpos"
        self.color = chess.WHITE
        self.answered_ply = -1

    def play(self) -> bool:
        """Follow the stream. Return True when the game is over, False if the stream dropped."""
        self.answered_ply = -1
        for event in self.client.bots.stream_game_state(self.game_id):
            if event["type"] == "gameFull":
                self.initial_fen = event.get("initialFen", "startpos")
                self.color = event["white"].get("id") == self.bot_id
                state = event["state"]
            elif event["type"] == "gameState":
                state = event
            else:
                continue  # chat messages and similar

            if state["status"] not in RUNNING:
                log.info("Game %s finished: %s", self.game_id, state["status"])
                return True
            self.answer(state)
        return False

    def answer(self, state: dict) -> None:
        board = build_board(self.initial_fen, state["moves"])
        ply = board.ply()
        if board.turn != self.color or board.is_game_over() or ply == self.answered_ply:
            return
        move = self.engine.play(board, think_limit(state, self.max_move_time)).move
        self.client.bots.make_move(self.game_id, move.uci())
        self.answered_ply = ply
        log.info("Game %s: played %s", self.game_id, board.san(move))
