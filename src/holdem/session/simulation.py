"""UI 없이 봇끼리 치는 시뮬레이션."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from holdem.bots.base import Bot
from holdem.engine.events import Event, HandEnded
from holdem.session.game import GameSession, SessionConfig
from holdem.session.records import HandRecorder


@dataclass(frozen=True, slots=True)
class SimulatedHand:
    number: int
    events: tuple[Event, ...]
    net: tuple[int, ...]
    """좌석별 손익."""


def simulate(
    bots: Sequence[Bot],
    hand_numbers: range,
    session_seed: int,
    config: SessionConfig | None = None,
    recorder: HandRecorder | None = None,
) -> Iterator[SimulatedHand]:
    session = GameSession(
        bots, session_seed, config, recorder=recorder, first_hand=hand_numbers.start
    )
    for number in hand_numbers:
        events = session.start_hand()
        while session.current_actor is not None:
            events += session.play_bot()
        ended = events[-1]
        assert isinstance(ended, HandEnded)
        yield SimulatedHand(number, tuple(events), ended.net)


def simulate_with_reset(
    bots: Sequence[Bot], hand_numbers: range, session_seed: int
) -> Iterator[SimulatedHand]:
    """매 핸드 스택을 되돌리며 친다. 성향을 잴 때 스택 깊이의 영향을 없앤다.

    핸드마다 시드가 따로라, 틸트를 끄면 핸드 범위를 나눠 돌려도 결과가 같다.
    """
    return simulate(bots, hand_numbers, session_seed, SessionConfig(reset_stacks=True))
