import random
import shutil
import socket
import threading
import time
from datetime import timedelta
from types import SimpleNamespace

import berserk
import chess
import chess.engine
import pytest
from berserk.exceptions import BerserkError

from lichess_bot import bot as bot_module
from lichess_bot.bot import NETWORK_ERRORS, Bot
from lichess_bot.challenges import decline_reason
from lichess_bot.config import Config
from lichess_bot.game import Game, build_board, think_limit
from lichess_bot.session import LichessSession

STOCKFISH = shutil.which("stockfish") or "/usr/games/stockfish"


class FakeEngine:
    """Always plays the first legal move."""

    def play(self, board, limit):
        return SimpleNamespace(move=next(iter(board.legal_moves)))


class FakeLichess:
    """A tiny in-memory Lichess: the opponent plays random moves."""

    def __init__(self, bot_is_white, drop_after=None, seed=1):
        self.bots = self
        self.account = SimpleNamespace(get=lambda: {"id": "mybot"})
        self.bot_is_white = bot_is_white
        self.board = chess.Board()
        self.random = random.Random(seed)
        self.drop_after = drop_after
        self.posted = []

    def state(self):
        over = self.board.is_game_over() or self.board.ply() >= 60
        return {
            "type": "gameState",
            "moves": " ".join(m.uci() for m in self.board.move_stack),
            "wtime": 3000,
            "btime": 3000,
            "winc": 0,
            "binc": 0,
            "status": "mate" if over else "started",
        }

    def stream_game_state(self, game_id):
        white, black = ("mybot", "human") if self.bot_is_white else ("human", "mybot")
        yield {
            "type": "gameFull",
            "initialFen": "startpos",
            "white": {"id": white},
            "black": {"id": black},
            "state": self.state(),
        }
        while True:
            if self.drop_after is not None and self.board.ply() >= self.drop_after:
                self.drop_after = None
                raise BerserkError("connection lost")
            if self.board.turn != self.bot_is_white and self.state()["status"] == "started":
                self.board.push(self.random.choice(list(self.board.legal_moves)))
            state = self.state()
            yield state
            if state["status"] != "started":
                return

    def make_move(self, game_id, uci):
        move = chess.Move.from_uci(uci)
        assert self.board.turn == self.bot_is_white, "moved out of turn"
        assert move in self.board.legal_moves, "illegal move"
        self.board.push(move)
        self.posted.append(uci)


def challenge(**changes):
    return {"variant": {"key": "standard"}, "speed": "blitz", "rated": False} | changes


def test_board_is_rebuilt_from_moves():
    board = build_board("startpos", "e2e4 e7e5 g1f3")
    assert board.ply() == 3
    assert board.piece_at(chess.F3).symbol() == "N"


def test_clocks_accept_milliseconds_and_timedelta():
    limit = think_limit(
        {"wtime": 60000, "btime": timedelta(seconds=30), "winc": 2000, "binc": 0}, 1.5
    )
    assert (limit.white_clock, limit.black_clock, limit.white_inc) == (60, 30, 2)
    assert limit.time == 1.5


def test_engine_respects_max_move_time():
    state = {"wtime": 300000, "btime": 300000, "winc": 3000, "binc": 3000}
    with chess.engine.SimpleEngine.popen_uci(STOCKFISH) as engine:
        start = time.monotonic()
        engine.play(chess.Board(), think_limit(state, 0.3))
    assert time.monotonic() - start < 1.5


@pytest.mark.parametrize(
    "item, active, expected",
    [
        (challenge(), 0, None),
        (challenge(variant={"key": "atomic"}), 0, "standard"),
        (challenge(speed="correspondence"), 0, "timeControl"),
        (challenge(rated=True), 0, "casual"),
        (challenge(), 1, "later"),
    ],
)
def test_challenge_rules(item, active, expected):
    assert decline_reason(item, active, max_games=1, accept_rated=False) == expected


@pytest.mark.parametrize("white", [True, False])
def test_plays_only_its_own_side(white):
    lichess = FakeLichess(bot_is_white=white)
    assert Game(lichess, FakeEngine(), "abc", "mybot").play()
    own_moves = [m.uci() for m in lichess.board.move_stack[0 if white else 1 :: 2]]
    assert lichess.posted == own_moves


def test_same_position_is_answered_once():
    lichess = FakeLichess(bot_is_white=True)
    game = Game(lichess, FakeEngine(), "abc", "mybot")
    state = lichess.state()
    game.answer(state)
    game.answer(state)  # for example, a draw offer repeats the same position
    assert len(lichess.posted) == 1


def test_silent_connection_times_out(monkeypatch):
    monkeypatch.setattr(LichessSession, "timeout", (1, 0.3))
    with socket.create_server(("127.0.0.1", 0)) as server:

        def answer_then_go_silent():
            connection, _ = server.accept()
            connection.recv(4096)
            connection.sendall(
                b"HTTP/1.1 200 OK\r\nContent-Type: application/x-ndjson\r\n"
                b"Transfer-Encoding: chunked\r\n\r\n1\r\n\n\r\n"
            )
            time.sleep(2)
            connection.close()

        threading.Thread(target=answer_then_go_silent, daemon=True).start()
        url = f"http://127.0.0.1:{server.getsockname()[1]}"
        client = berserk.Client(LichessSession("x"), base_url=url)
        start = time.monotonic()
        with pytest.raises(NETWORK_ERRORS):
            list(client.bots.stream_incoming_events())
        assert time.monotonic() - start < 1.5


def test_missing_token_stops_with_clear_message(monkeypatch):
    monkeypatch.delenv("LICHESS_TOKEN", raising=False)
    with pytest.raises(SystemExit, match="LICHESS_TOKEN"):
        Config.from_env()


@pytest.mark.parametrize("white", [True, False])
def test_full_game_with_stockfish_survives_disconnect(white, monkeypatch, caplog):
    caplog.set_level("INFO")
    monkeypatch.setattr(bot_module.time, "sleep", lambda _: None)
    lichess = FakeLichess(bot_is_white=white, drop_after=6)
    bot = Bot(lichess, Config(token="x", stockfish_path=STOCKFISH, skill_level=5))
    bot.handle({"type": "gameStart", "game": {"gameId": "abc"}})
    bot.handle({"type": "gameStart", "game": {"gameId": "abc"}})  # duplicate event
    for thread in threading.enumerate():
        if thread is not threading.current_thread() and thread.daemon:
            thread.join(timeout=60)
    deadline = time.monotonic() + 60
    while bot.active and time.monotonic() < deadline:
        threading.Event().wait(0.05)
    assert not bot.active
    assert "Waiting for challenges" in caplog.text
    assert lichess.state()["status"] == "mate"
