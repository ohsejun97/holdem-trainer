"""봇 네 명의 성향. 모두 같은 RuleBot이고 숫자만 다르다."""

from dataclasses import replace
from enum import Enum

from holdem.bots.params import BotParams
from holdem.bots.rule_bot import RuleBot


class BotKind(Enum):
    CALLER = "콜쟁이"
    NIT = "소심이"
    MANIAC = "공격러"
    SOLID = "기본기"


# 프리플랍 범위 네 개는 scripts/calibrate_bots.py로 VPIP/PFR 목표에 맞춘 값이다
PROFILES: dict[BotKind, BotParams] = {
    BotKind.CALLER: BotParams(
        enter_range=0.525,
        raise_range=0.113,
        call_raise_range=0.400,
        reraise_range=0.025,
        aggression=0.25,
        stickiness=0.12,
        bluff=0.05,
        mistake=0.08,
        position_awareness=0.1,
        tilt=0.4,
        size_bias=-0.3,
    ),
    BotKind.NIT: BotParams(
        enter_range=0.216,
        raise_range=0.142,
        call_raise_range=0.126,
        reraise_range=0.033,
        aggression=0.45,
        stickiness=-0.07,
        bluff=0.05,
        mistake=0.05,
        position_awareness=0.3,
        tilt=0.2,
        size_bias=0.0,
    ),
    BotKind.MANIAC: BotParams(
        enter_range=0.418,
        raise_range=0.322,
        call_raise_range=0.297,
        reraise_range=0.104,
        aggression=0.9,
        stickiness=0.02,
        bluff=0.55,
        mistake=0.07,
        position_awareness=0.3,
        tilt=0.8,
        size_bias=0.4,
    ),
    BotKind.SOLID: BotParams(
        enter_range=0.240,
        raise_range=0.247,
        call_raise_range=0.178,
        reraise_range=0.060,
        aggression=0.65,
        stickiness=0.0,
        bluff=0.25,
        mistake=0.04,
        position_awareness=0.8,
        tilt=0.15,
        size_bias=0.0,
    ),
}


def create_bot(kind: BotKind, *, tilt: bool = True) -> RuleBot:
    params = PROFILES[kind]
    return RuleBot(kind.value, params if tilt else replace(params, tilt=0.0))
