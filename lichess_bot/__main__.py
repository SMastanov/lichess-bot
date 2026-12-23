"""Entry point: python -m lichess_bot [--ai LEVEL]"""

import argparse
import logging

import berserk
from dotenv import load_dotenv

from .bot import Bot
from .config import Config
from .session import LichessSession

log = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Lichess bot powered by Stockfish")
    parser.add_argument(
        "--ai", type=int, choices=range(1, 9), metavar="1-8", help="start a game against Lichess AI"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    config = Config.from_env()
    client = berserk.Client(LichessSession(config.token))

    bot = Bot(client, config)
    log.info("Logged in as %s", bot.bot_id)
    if args.ai:
        client.challenges.create_ai(level=args.ai, clock_limit=300, clock_increment=3)
    else:
        bot.announce_waiting()
    try:
        bot.run()
    except KeyboardInterrupt:
        log.info("Stopped")


if __name__ == "__main__":
    main()
