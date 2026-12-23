# Lichess Bot

[![CI](https://github.com/SMastanov/lichess-bot/actions/workflows/ci.yml/badge.svg)](https://github.com/SMastanov/lichess-bot/actions/workflows/ci.yml)

A Python bot that plays chess on [Lichess](https://lichess.org) through the Bot API. Moves are chosen by [Stockfish](https://stockfishchess.org); this project handles everything around the engine: events, challenges, clocks, reconnects and deployment.

The bot plays as [samadbot](https://lichess.org/@/samadbot).

## How it works

```mermaid
flowchart LR
    L[Lichess API] -- challenge, gameStart --> B[bot.py<br>event loop]
    B -- accept or decline --> L
    B -- one thread per game --> G[game.py]
    L -- opponent moves, clocks --> G
    G -- position --> S[Stockfish]
    S -- best move --> G
    G -- our move --> L
```

- The board is rebuilt from the full move list on every update, so it always matches the server.
- Stockfish receives the real clocks and manages its own time, with a limit per move.
- Dropped or silent connections are detected and retried with a growing delay, and running games continue.
- The API token is read from the environment and never stored in the code.

## Run

You need a Lichess **bot account** and a token with the `bot:play` permission.

```bash
cp .env.example .env      # then add your token
docker compose up --build
```

Without Docker (Stockfish must be installed):

```bash
pip install -r requirements.txt
python -m lichess_bot          # wait for challenges
python -m lichess_bot --ai 3   # start a game against Lichess AI level 3
```

The bot keeps running after a game and waits for the next challenge. Stop it with Ctrl+C.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `LICHESS_TOKEN` | required | API token |
| `SKILL_LEVEL` | `10` | Stockfish strength, 0 to 20 |
| `ACCEPT_RATED` | `false` | accept rated challenges |
| `MAX_GAMES` | `1` | games played at the same time |
| `MAX_MOVE_TIME` | `1.0` | longest thinking time per move, in seconds |
| `STOCKFISH_PATH` | found on `PATH` | path to the engine |

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use an in-memory Lichess, so they need no account. They include full games with a real Stockfish and a simulated connection loss. GitHub Actions runs them on every push and builds the Docker image.
