"""HTTP session that never waits forever on a dead connection."""

import berserk

# Lichess sends an empty line every few seconds, so 30 silent seconds mean the stream is dead.
TIMEOUT = (10, 30)  # seconds to connect, seconds between two chunks of data


class LichessSession(berserk.TokenSession):
    timeout = TIMEOUT

    def request(self, *args, **kwargs):
        kwargs.setdefault("timeout", self.timeout)
        return super().request(*args, **kwargs)
