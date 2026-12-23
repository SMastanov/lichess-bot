"""Listens to Lichess events and runs each game in its own thread."""

import logging
import threading
import time

import chess.engine
from berserk.exceptions import BerserkError
from requests.exceptions import RequestException

from .challenges import decline_reason
from .config import Config
from .game import Game

log = logging.getLogger(__name__)

NETWORK_ERRORS = (BerserkError, RequestException)
MAX_RETRIES = 10


class Bot:
    def __init__(self, client, config: Config):
        self.client = client
        self.config = config
        self.bot_id = client.account.get()["id"]
        self.active: set[str] = set()
        self.lock = threading.Lock()

    def announce_waiting(self) -> None:
        log.info("Waiting for challenges at https://lichess.org/@/%s (Ctrl+C to stop)", self.bot_id)

    def run(self) -> None:
        """Listen forever and reconnect with a growing delay if the connection drops."""
        delay = 1
        while True:
            try:
                for event in self.client.bots.stream_incoming_events():
                    delay = 1
                    self.handle(event)
                log.warning("Event stream closed")
            except NETWORK_ERRORS as error:
                log.warning("Connection problem: %s", error)
            time.sleep(delay)
            delay = min(delay * 2, 60)

    def handle(self, event: dict) -> None:
        if event["type"] == "challenge":
            self.answer_challenge(event["challenge"])
        elif event["type"] == "gameStart":
            self.start_game(event["game"]["gameId"])

    def answer_challenge(self, challenge: dict) -> None:
        if challenge.get("challenger", {}).get("id") == self.bot_id:
            return  # our own outgoing challenge
        reason = decline_reason(
            challenge, len(self.active), self.config.max_games, self.config.accept_rated
        )
        try:
            if reason:
                self.client.bots.decline_challenge(challenge["id"], reason=reason)
                log.info("Declined challenge %s: %s", challenge["id"], reason)
            else:
                self.client.bots.accept_challenge(challenge["id"])
                log.info("Accepted challenge %s", challenge["id"])
        except NETWORK_ERRORS as error:
            log.warning("Could not answer challenge %s: %s", challenge["id"], error)

    def start_game(self, game_id: str) -> None:
        with self.lock:
            if game_id in self.active:
                return  # Lichess repeats gameStart after a reconnect
            self.active.add(game_id)
        threading.Thread(target=self.play_game, args=(game_id,), daemon=True).start()

    def play_game(self, game_id: str) -> None:
        log.info("Game started: https://lichess.org/%s", game_id)
        try:
            with chess.engine.SimpleEngine.popen_uci(self.config.stockfish_path) as engine:
                engine.configure({"Skill Level": self.config.skill_level})
                game = Game(self.client, engine, game_id, self.bot_id, self.config.max_move_time)
                for attempt in range(MAX_RETRIES):
                    try:
                        if game.play():
                            return
                    except NETWORK_ERRORS as error:
                        log.warning("Game %s: %s", game_id, error)
                    time.sleep(min(2**attempt, 15))
                log.error("Game %s: gave up after %d retries", game_id, MAX_RETRIES)
        except Exception:
            log.exception("Game %s crashed", game_id)
        finally:
            with self.lock:
                self.active.discard(game_id)
                idle = not self.active
            if idle:
                self.announce_waiting()
