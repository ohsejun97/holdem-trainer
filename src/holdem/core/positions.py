"""버튼을 기준으로 한 자리 이름."""

from enum import Enum


class Position(Enum):
    UTG = "UTG"
    HJ = "HJ"
    CO = "CO"
    BTN = "BTN"
    SB = "SB"
    BB = "BB"


# 버튼부터 시계 방향. 두 명이면 버튼이 SB를 겸한다.
_FROM_BUTTON = {
    2: (Position.BTN, Position.BB),
    3: (Position.BTN, Position.SB, Position.BB),
    4: (Position.BTN, Position.SB, Position.BB, Position.CO),
    5: (Position.BTN, Position.SB, Position.BB, Position.UTG, Position.CO),
    6: (Position.BTN, Position.SB, Position.BB, Position.UTG, Position.HJ, Position.CO),
}


def position_of(seat: int, button: int, player_count: int) -> Position:
    return _FROM_BUTTON[player_count][(seat - button) % player_count]
