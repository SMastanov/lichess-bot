FROM python:3.13-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends stockfish \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY lichess_bot ./lichess_bot

RUN useradd --create-home bot
USER bot

ENV STOCKFISH_PATH=/usr/games/stockfish
CMD ["python", "-m", "lichess_bot"]
