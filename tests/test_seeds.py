"""용도별 시드의 재현성과, rng에서 원본 시드가 드러나지 않는지 확인한다."""

from itertools import product
from typing import Any

import numpy as np
import pytest

from holdem.session.seeds import SeedSource, derive_seed, new_session_seed


def test_seed_is_sha256_of_session_hand_and_purpose() -> None:
    """외부 도구로 계산한 값과 비교한다. 이 값이 바뀌면 저장된 핸드의 시드 의미가 달라진다.

    printf 'holdem-seed-v1|42|7|deck' | sha256sum
    """
    expected = "e3e9e42d740c9bf1721672af5084fcb183834b7abffc4ecee50fbb402442d595"
    assert derive_seed(42, 7, "deck") == int(expected, 16)


def test_seeds_differ_by_session_hand_and_purpose() -> None:
    purposes = ["deck", "equity:0", "equity:1", "delay", *(f"bot:{seat}" for seat in range(5))]
    combos = list(product(range(20), range(20), purposes))
    assert len({derive_seed(*combo) for combo in combos}) == len(combos)


def test_same_source_gives_same_numbers() -> None:
    a, b = SeedSource(123), SeedSource(123)
    assert a.deck_rng(5).random() == b.deck_rng(5).random()
    assert a.delay_rng(5).random() == b.delay_rng(5).random()
    assert a.bot_rng(5, 2).random() == b.bot_rng(5, 2).random()
    assert a.equity_rng(5, 1).random() == b.equity_rng(5, 1).random()


def reachable_integers(rng: np.random.Generator) -> set[int]:
    """rng 객체에서 꺼낼 수 있는 모든 정수."""
    found: set[int] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list | tuple | np.ndarray):
            for item in value:
                walk(item)
        elif isinstance(value, int | np.integer):
            found.add(int(value))

    seed_seq = rng.bit_generator.seed_seq
    walk(rng.bit_generator.state)
    walk(getattr(seed_seq, "entropy", None))
    walk(getattr(seed_seq, "spawn_key", None))
    walk(getattr(seed_seq, "pool", None))
    walk(getattr(seed_seq, "state", None))
    return found


@pytest.mark.parametrize("session_seed", [42, 2**100 + 12345])
def test_bot_rng_does_not_expose_session_or_deck_seed(session_seed: int) -> None:
    source = SeedSource(session_seed)
    exposed = reachable_integers(source.bot_rng(3, 1)) | reachable_integers(source.equity_rng(3, 0))
    # 봇이 볼 수 있는 것은 자기 시드뿐이다. 이 확인이 없으면 검사가 헛돌 수 있다
    assert derive_seed(session_seed, 3, "bot:1") in exposed
    assert session_seed not in exposed
    assert derive_seed(session_seed, 3, "deck") not in exposed
    assert derive_seed(session_seed, 3, "bot:2") not in exposed


def test_leak_check_catches_seed_sequence_spawn() -> None:
    """금지한 방식(SeedSequence.spawn)이라면 위 검사에 걸리는지 확인한다."""
    child = np.random.SeedSequence(987654321).spawn(1)[0]
    assert 987654321 in reachable_integers(np.random.default_rng(child))


def test_new_session_seed_is_large_and_random() -> None:
    seeds = {new_session_seed() for _ in range(100)}
    assert len(seeds) == 100
    assert max(seeds).bit_length() > 100


def test_negative_seed_is_rejected() -> None:
    with pytest.raises(ValueError):
        SeedSource(-1)
