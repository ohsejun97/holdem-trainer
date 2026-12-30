"""용도별 시드. 세션 시드 하나에서 덱, 봇, 승률, 딜레이 난수를 따로 만든다.

SHA-256은 거꾸로 풀 수 없으므로, 봇이 자기 rng를 들여다봐도 세션 시드나 덱 시드를 알 수 없다.
단, 세션 시드가 작은 수면 하나씩 대입해 맞힐 수 있어 실제 플레이는 128비트 난수를 쓴다.
"""

import hashlib
import secrets
from random import Random

import numpy as np

_VERSION = "holdem-seed-v1"


def new_session_seed() -> int:
    return secrets.randbits(128)


def derive_seed(session_seed: int, hand_number: int, purpose: str) -> int:
    text = f"{_VERSION}|{session_seed}|{hand_number}|{purpose}"
    return int.from_bytes(hashlib.sha256(text.encode()).digest())


class SeedSource:
    """세션 시드를 아는 유일한 객체. session 밖으로 넘기지 않고, 만든 rng만 넘긴다."""

    def __init__(self, session_seed: int) -> None:
        if session_seed < 0:
            raise ValueError("세션 시드는 0 이상이어야 합니다")
        self.session_seed = session_seed

    def deck_seed(self, hand_number: int) -> int:
        """기록용. 봇에게 넘기면 안 된다."""
        return derive_seed(self.session_seed, hand_number, "deck")

    def deck_rng(self, hand_number: int) -> Random:
        return Random(self.deck_seed(hand_number))

    def bot_rng(self, hand_number: int, seat: int) -> np.random.Generator:
        return self._numpy_rng(hand_number, f"bot:{seat}")

    def equity_rng(self, hand_number: int, decision: int) -> np.random.Generator:
        """승률 패널용. 결정마다 따로 만들어, 나중에 그 값만 다시 계산해도 같게 한다."""
        return self._numpy_rng(hand_number, f"equity:{decision}")

    def delay_rng(self, hand_number: int) -> Random:
        return Random(derive_seed(self.session_seed, hand_number, "delay"))

    def seating_rng(self, hand_number: int) -> Random:
        """봇 자리를 섞는 난수."""
        return Random(derive_seed(self.session_seed, hand_number, "seating"))

    def _numpy_rng(self, hand_number: int, purpose: str) -> np.random.Generator:
        return np.random.default_rng(derive_seed(self.session_seed, hand_number, purpose))
