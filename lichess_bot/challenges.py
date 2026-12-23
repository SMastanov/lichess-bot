"""Decides which incoming challenges the bot accepts."""

ALLOWED_SPEEDS = {"bullet", "blitz", "rapid", "classical"}


def decline_reason(challenge: dict, active_games: int, max_games: int, accept_rated: bool):
    """Return a Lichess decline reason, or None if the challenge is fine."""
    if challenge["variant"]["key"] != "standard":
        return "standard"
    if challenge["speed"] not in ALLOWED_SPEEDS:
        return "timeControl"
    if challenge["rated"] and not accept_rated:
        return "casual"
    if active_games >= max_games:
        return "later"
    return None
