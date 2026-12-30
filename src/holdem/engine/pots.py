"""메인팟/사이드팟 나누기와 분배. 상태가 없는 함수만 둔다."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Pot:
    amount: int
    eligible: tuple[int, ...]
    """이 팟을 딸 수 있는 좌석."""


def uncalled_bet(committed: Mapping[int, int]) -> tuple[int, int] | None:
    """아무도 맞추지 않은 초과 벳의 (좌석, 금액). 없으면 None."""
    (seat, highest), (_, second) = sorted(
        committed.items(), key=lambda item: item[1], reverse=True
    )[:2]
    return (seat, highest - second) if highest > second else None


def build_pots(committed: Mapping[int, int], live: Sequence[int]) -> list[Pot]:
    """낸 금액에 따라 팟을 층으로 나눈다. 첫 번째가 메인팟이다.

    live는 폴드하지 않은 좌석이다. 폴드한 사람의 칩도 팟에 들어가지만 딸 수는 없다.
    """
    pots: list[Pot] = []
    floor = 0
    for ceiling in sorted({committed[seat] for seat in live}):
        amount = sum(min(chips, ceiling) - min(chips, floor) for chips in committed.values())
        if amount:
            pots.append(Pot(amount, tuple(s for s in live if committed[s] >= ceiling)))
        floor = ceiling
    return pots


def split_pot(pot: Pot, scores: Mapping[int, int], odd_chip_order: Sequence[int]) -> dict[int, int]:
    """승자끼리 똑같이 나누고, 남는 칩은 odd_chip_order 앞사람부터 1개씩 준다."""
    best = max(scores[seat] for seat in pot.eligible)
    winners = [s for s in odd_chip_order if s in pot.eligible and scores[s] == best]
    share, odd_chips = divmod(pot.amount, len(winners))
    return {seat: share + (i < odd_chips) for i, seat in enumerate(winners)}
