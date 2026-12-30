"""무작위 스택과 액션으로 많은 핸드를 돌려 규칙이 깨지지 않는지 본다."""

from itertools import pairwise
from random import Random

import pytest

from holdem.core.actions import Action
from holdem.core.hand_rank import evaluate
from holdem.engine.deck import Deck
from holdem.engine.events import ActionTaken, HandEnded, HandsRevealed
from holdem.engine.hand import HandState
from tests.helpers import events_of, stacks_of

HANDS_PER_SEED = 1_000


def random_action(hand: HandState, rng: Random) -> Action:
    legal = hand.legal_actions()
    choices = [Action.check()] * 3 if legal.can_check else [Action.fold(), Action.call()] * 2
    if legal.can_raise:
        spread = min(legal.max_raise_to, legal.min_raise_to * 3)
        choices += [
            legal.raise_action(legal.min_raise_to),
            legal.raise_action(rng.randint(legal.min_raise_to, spread)),
            legal.raise_action(legal.max_raise_to),
        ]
    return rng.choice(choices)


def expected_payout(hand: HandState, start: list[int]) -> list[float]:
    """팟을 나누지 않고 칩을 한 개 높이씩 쌓아 계산한 정산. 엔진과 다른 방법이라 대조가 된다."""
    committed = [0] * len(start)
    for event in events_of(hand.events, ActionTaken):
        committed[event.seat] += event.paid
    for seat, blind in zip(_blind_seats(hand), (25, 50), strict=True):
        committed[seat] += min(blind, start[seat])

    live = [p.seat for p in hand.players if not p.folded]
    shown = len(live) > 1
    scores = {s: evaluate(hand.players[s].hole_cards + hand.board) if shown else 0 for s in live}
    result = [float(s - c) for s, c in zip(start, committed, strict=True)]
    levels = sorted({0, *committed})
    for low, high in pairwise(levels):
        payers = [s for s in range(len(start)) if committed[s] >= high]
        contenders = [s for s in payers if s in scores]
        assert contenders, "폴드한 사람만 낸 층이 있다"
        best = max(scores[s] for s in contenders)
        winners = [s for s in contenders if scores[s] == best]
        for seat in winners:
            result[seat] += (high - low) * len(payers) / len(winners)
    return result


def _blind_seats(hand: HandState) -> tuple[int, int]:
    count = len(hand.players)
    first = hand.button if count == 2 else (hand.button + 1) % count
    return first, (first + 1) % count


@pytest.mark.parametrize("seed", range(10))
def test_random_hands_settle_correctly(seed: int) -> None:
    rng = Random(seed)
    for _ in range(HANDS_PER_SEED):
        count = rng.randint(2, 6)
        low, high = rng.choice([(1, 120), (1, 1_500), (2_000, 8_000)])
        start = [rng.randint(low, high) for _ in range(count)]
        hand = HandState(start, rng.randrange(count), Deck.shuffled(rng))
        steps = 0
        while not hand.is_complete:
            actor = hand.current_actor
            assert actor is not None and hand.players[actor].can_act
            hand.apply(random_action(hand, rng))
            steps += 1
            assert steps < 500, "핸드가 끝나지 않는다"

        assert sum(stacks_of(hand)) == sum(start)
        assert min(stacks_of(hand)) >= 0
        # 남는 칩은 팟마다 최대 1개씩 차이 날 수 있다
        assert stacks_of(hand) == pytest.approx(expected_payout(hand, start), abs=count)
        (ended,) = events_of(hand.events, HandEnded)
        assert sum(ended.net) == 0
        live = sum(not p.folded for p in hand.players)
        assert len(events_of(hand.events, HandsRevealed)) == (live > 1)
