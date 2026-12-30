"""봇의 정보 차단, 재현성, 규칙 준수, 성향."""

import inspect
from collections.abc import Callable
from dataclasses import replace
from random import Random

import numpy as np
import pytest
from bot_lab import TARGETS, Reports, measure

from holdem.analysis.board_texture import board_wetness
from holdem.bots import sizing
from holdem.bots.base import Bot
from holdem.bots.profiles import PROFILES, BotKind, create_bot
from holdem.bots.rule_bot import RuleBot
from holdem.bots.tilt import MAX_HANDS
from holdem.core.actions import Action, ActionType
from holdem.core.cards import parse_cards
from holdem.engine.hand import HandState
from holdem.session.simulation import simulate_with_reset
from holdem.session.view_builder import build_player_view
from holdem.view.hand_outcome import HandOutcome
from tests.helpers import (
    BB,
    BTN,
    CALL,
    CHECK,
    CO,
    FOLD,
    SB,
    UTG,
    make_hand,
    play,
    with_hidden_cards_changed,
)
from tests.test_player_view import random_decisions

KINDS = list(BotKind)
BIG_LOSS = HandOutcome(net=-3000, big_blind=50)
SMALL_LOSS = HandOutcome(net=-50, big_blind=50)


def decide(bot: Bot, hand: HandState, seed: int) -> Action:
    return bot.decide(build_player_view(hand), np.random.default_rng(seed))


def tilted_bot(kind: BotKind) -> RuleBot:
    bot = RuleBot(kind.value, replace(PROFILES[kind], tilt=1.0))
    bot.on_hand_end(BIG_LOSS)
    assert bot.is_tilted
    return bot


def frequency(
    bot: Bot, hand: HandState, wanted: Callable[[Action], bool], tries: int = 200
) -> float:
    return sum(wanted(decide(bot, hand, seed)) for seed in range(tries)) / tries


def is_aggressive(action: Action) -> bool:
    return action.type in (ActionType.BET, ActionType.RAISE)


# --- 정보 차단 ---


@pytest.mark.parametrize("make", [create_bot, tilted_bot], ids=["평소", "틸트"])
def test_changing_hidden_cards_never_changes_bot_decisions(make: Callable[[BotKind], Bot]) -> None:
    """모든 봇이, 볼 수 없는 카드를 전부 바꿔도 같은 시드에서 같은 액션과 금액을 고른다."""
    rng = Random(8)
    bots = [make(kind) for kind in KINDS]
    compared = aggressive = 0
    for i, hand in enumerate(random_decisions(hands=100, seed=8)):
        changed = with_hidden_cards_changed(hand, rng)
        for bot in bots:
            action = decide(bot, hand, seed=i)
            assert decide(bot, changed, seed=i) == action
            compared += 1
            aggressive += is_aggressive(action)
    assert compared > 1_000
    assert aggressive > 100  # 금액까지 비교되는 경우가 충분했는지


def test_bots_do_not_know_each_other() -> None:
    """봇에게 넘어가는 것은 View, 난수, 자기 손익뿐이다. 상대가 누구인지도 알 수 없다."""
    assert list(inspect.signature(RuleBot.decide).parameters) == ["self", "view", "rng"]
    assert list(inspect.signature(RuleBot.on_hand_end).parameters) == ["self", "outcome"]


# --- 재현성과 규칙 준수 ---


def test_same_seed_replays_the_same_session() -> None:
    def run(seed: int) -> list[object]:
        bots = [create_bot(kind) for kind in [*KINDS, BotKind.SOLID]]
        return [hand.events for hand in simulate_with_reset(bots, range(40), seed)]

    assert run(1) == run(1)
    assert run(1) != run(2)


def test_hands_can_be_split_across_processes_without_tilt() -> None:
    def run(numbers: range) -> list[object]:
        bots = [create_bot(kind, tilt=False) for kind in [*KINDS, BotKind.SOLID]]
        return [hand.events for hand in simulate_with_reset(bots, numbers, 3)]

    assert run(range(30)) == run(range(12)) + run(range(12, 30))


@pytest.mark.parametrize("kind", KINDS)
def test_every_decision_is_legal(kind: BotKind) -> None:
    """짧은 스택, 막힌 레이즈 권한 등 온갖 상황에서 규칙에 맞는 액션만 고른다."""
    bot = create_bot(kind)
    for i, hand in enumerate(random_decisions(hands=100, seed=9)):
        assert hand.legal_actions().allows(decide(bot, hand, seed=i))


def test_decisions_are_mixed() -> None:
    """같은 상황에서도 매번 똑같이 치지 않는다."""
    hand = make_hand(hole={UTG: "As Td"})
    actions = {decide(create_bot(BotKind.MANIAC), hand, seed) for seed in range(100)}
    assert len(actions) >= 3


# --- 벳 사이즈 ---


def test_sizing_never_receives_hand_strength() -> None:
    """사이즈를 정하는 함수에 내 패나 벳하는 이유가 들어가지 않는다."""
    allowed = {
        "pot", "call_amount", "current_bet", "wetness", "size_bias", "rng",
        "raises", "limpers", "big_blind",
    }  # fmt: skip
    for function in (sizing.postflop_target, sizing.preflop_target):
        assert set(inspect.signature(function).parameters) <= allowed


def test_board_wetness() -> None:
    assert board_wetness(parse_cards("Ks 7d 2c")) == 0
    assert board_wetness(parse_cards("Js Ts 9s")) == 1
    assert 0 < board_wetness(parse_cards("Ks 8s 7d")) < 1


# --- 성향: 플레이어가 배울 것 ---


def facing_pot_bet(hole: str, board: str) -> HandState:
    """버튼에서 콜한 뒤 플랍에서 UTG의 팟 크기 벳을 받았다."""
    hand = make_hand(hole={BTN: hole}, board=board)
    play(hand, (UTG, Action.raise_to(150)), (CO, FOLD), (BTN, CALL), (SB, FOLD), (BB, FOLD))
    play(hand, (UTG, Action.bet(375)))
    return hand


def test_caller_calls_and_nit_folds_with_a_weak_pair() -> None:
    hand = facing_pot_bet("8s 7s", "Kh 8c 3d")
    folds = {k: frequency(create_bot(k), hand, lambda a: a == FOLD) for k in KINDS}
    assert folds[BotKind.CALLER] < 0.4 < folds[BotKind.NIT]


def test_maniac_bluffs_and_caller_does_not() -> None:
    hand = make_hand(hole={BTN: "6s 5s"}, board="Kh Qc 2d")
    play(hand, (UTG, Action.raise_to(150)), (CO, FOLD), (BTN, CALL), (SB, FOLD), (BB, FOLD))
    play(hand, (UTG, CHECK))
    bets = {k: frequency(create_bot(k), hand, is_aggressive) for k in KINDS}
    assert bets[BotKind.MANIAC] > 0.3
    assert bets[BotKind.CALLER] < 0.1 and bets[BotKind.NIT] < 0.1


def test_solid_bot_plays_k9_offsuit_by_position() -> None:
    """플레이어 약점 4번: K9 오프수트를 첫 자리와 버튼에서 똑같이 치면 안 된다."""
    first = make_hand(hole={UTG: "Ks 9d"})
    button = make_hand(hole={BTN: "Ks 9d"})
    play(button, (UTG, FOLD), (CO, FOLD))
    bot = create_bot(BotKind.SOLID)
    assert frequency(bot, first, is_aggressive) < 0.05
    assert frequency(bot, button, is_aggressive) > 0.8


@pytest.fixture(scope="module")
def reports() -> Reports:
    return measure(PROFILES, 3_000, seed=4242, tilt=False)


def test_vpip_and_pfr_match_targets(reports: Reports) -> None:
    """빠른 회귀 검사. 정식 10,000핸드 측정은 scripts/measure_bots.py가 한다."""
    for kind, (vpip, pfr) in TARGETS.items():
        assert reports[kind].stats.vpip == pytest.approx(vpip, abs=3), kind
        assert reports[kind].stats.pfr == pytest.approx(pfr, abs=3), kind
    for i, name in enumerate(("vpip", "pfr")):
        by_target = sorted(KINDS, key=lambda k: TARGETS[k][i])
        assert sorted(KINDS, key=lambda k: getattr(reports[k].stats, name)) == by_target


def test_nit_big_bets_are_mostly_real_and_maniac_ones_are_not(reports: Reports) -> None:
    def strong(kind: BotKind) -> float:
        return reports[kind].strong_big_bets / reports[kind].big_bets

    assert strong(BotKind.NIT) > 0.7
    assert strong(BotKind.MANIAC) < 0.6


def test_bet_size_does_not_reveal_strength(reports: Reports) -> None:
    """큰 벳과 작은 벳에서 강한 패의 비율이 비슷하다."""
    for kind, r in reports.items():
        big = r.strong_big_bets / r.big_bets
        small = r.strong_small_bets / r.small_bets
        assert big == pytest.approx(small, abs=0.15), kind


# --- 틸트 ---


def test_big_loss_starts_tilt_and_it_wears_off() -> None:
    bot = create_bot(BotKind.MANIAC)
    bot.on_hand_end(SMALL_LOSS)
    assert not bot.is_tilted
    bot.on_hand_end(BIG_LOSS)
    lasted = 0
    while bot.is_tilted:
        bot.on_hand_end(SMALL_LOSS)
        lasted += 1
    assert lasted == round(MAX_HANDS * PROFILES[BotKind.MANIAC].tilt)


def test_tilt_can_be_turned_off() -> None:
    bot = create_bot(BotKind.MANIAC, tilt=False)
    bot.on_hand_end(BIG_LOSS)
    assert not bot.is_tilted


def test_tilt_loosens_play() -> None:
    hand = make_hand(hole={UTG: "Qs 5d"})
    calm = frequency(create_bot(BotKind.MANIAC), hand, lambda a: a != FOLD)
    wild = frequency(tilted_bot(BotKind.MANIAC), hand, lambda a: a != FOLD)
    assert wild > calm + 0.2


def test_parameters_can_be_recorded() -> None:
    bot = create_bot(BotKind.SOLID)
    assert bot.version and bot.name == "기본기"
    assert {"aggression", "tilt", "mistake"} <= set(bot.parameters)
