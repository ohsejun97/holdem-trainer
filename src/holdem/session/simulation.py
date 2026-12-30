"""UI 없이 봇끼리 치는 시뮬레이션."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from holdem.bots.base import Bot
from holdem.engine.deck import Deck
from holdem.engine.events import Event, HandEnded
from holdem.engine.hand import HandState
from holdem.session.seeds import SeedSource
from holdem.session.view_builder import build_player_view
from holdem.view.hand_outcome import HandOutcome


@dataclass(frozen=True, slots=True)
class SimulatedHand:
    number: int
    events: tuple[Event, ...]
    net: tuple[int, ...]
    """좌석별 손익."""


def simulate_with_reset(
    bots: Sequence[Bot],
    hand_numbers: range,
    session_seed: int,
    *,
    stack: int = 5000,
    small_blind: int = 25,
    big_blind: int = 50,
) -> Iterator[SimulatedHand]:
    """매 핸드 스택을 되돌리며 친다. 성향을 잴 때 스택 깊이의 영향을 없앤다.

    핸드마다 시드가 따로라, 틸트를 끄면 핸드 범위를 나눠 돌려도 결과가 같다.
    """
    seeds = SeedSource(session_seed)
    for number in hand_numbers:
        hand = HandState(
            [stack] * len(bots),
            number % len(bots),
            Deck.shuffled(seeds.deck_rng(number)),
            small_blind=small_blind,
            big_blind=big_blind,
        )
        rngs = [seeds.bot_rng(number, seat) for seat in range(len(bots))]
        while hand.current_actor is not None:
            seat = hand.current_actor
            hand.apply(bots[seat].decide(build_player_view(hand), rngs[seat]))
        ended = hand.events[-1]
        assert isinstance(ended, HandEnded)
        for bot, net in zip(bots, ended.net, strict=True):
            bot.on_hand_end(HandOutcome(net, big_blind))
        yield SimulatedHand(number, tuple(hand.events), ended.net)
