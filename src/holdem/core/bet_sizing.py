"""벳 사이즈 버튼의 금액 계산. UI와 봇이 같은 계산을 쓴다."""

from dataclasses import dataclass
from typing import Final

from holdem.core.actions import Action, LegalActions, Street

POT_PERCENTS: Final = (20, 30, 50, 75, 100)
OPEN_SIZES_TENTH_BB: Final = (25, 30, 40)  # 2.5BB, 3BB, 4BB


@dataclass(frozen=True, slots=True)
class SizeOption:
    label: str
    to: int
    """이 버튼을 눌렀을 때 이번 라운드에 내가 낸 총액."""
    action: Action | None
    """None이면 버튼을 비활성화한다."""
    is_all_in: bool


def pot_raise_to(current_bet: int, pot: int, call_amount: int, percent: int) -> int:
    """팟 비율 벳/레이즈의 총액 = 현재 최고 벳 + 비율 x (현재 팟 + 콜 금액).

    pot에는 이번 라운드에 나온 벳이 들어 있어야 한다. 1칩 미만은 반올림한다.
    """
    return current_bet + (percent * (pot + call_amount) + 50) // 100


def size_options(
    legal: LegalActions,
    *,
    street: Street,
    pot: int,
    current_bet: int,
    my_street_bet: int,
    big_blind: int,
) -> list[SizeOption]:
    """상황에 맞는 사이즈 버튼 목록. 마지막은 항상 올인이다."""
    if street == Street.PREFLOP and current_bet <= big_blind:
        sizes = [
            (f"{tenth / 10:g}BB", (tenth * big_blind + 5) // 10) for tenth in OPEN_SIZES_TENTH_BB
        ]
    else:
        call_amount = current_bet - my_street_bet
        sizes = [
            (f"{percent}%", pot_raise_to(current_bet, pot, call_amount, percent))
            for percent in POT_PERCENTS
        ]

    options = [_size_option(legal, label, to) for label, to in sizes]
    all_in = legal.all_in_action()
    options.append(SizeOption("올인", legal.max_raise_to, all_in, is_all_in=True))
    return options


def _size_option(legal: LegalActions, label: str, to: int) -> SizeOption:
    capped = min(to, legal.max_raise_to)
    enabled = legal.can_raise and capped >= legal.min_raise_to
    return SizeOption(
        label=label,
        to=capped,
        action=legal.raise_action(capped) if enabled else None,
        is_all_in=capped == legal.max_raise_to,
    )
