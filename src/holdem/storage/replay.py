"""저장한 핸드를 처음부터 다시 진행한다.

봇을 다시 돌리지 않고 저장된 덱과 액션을 엔진에 넣는다. 봇 코드가 바뀌어도 옛날 핸드가
그대로 재생되고, 결과가 기록과 다르면 바로 알 수 있다.
"""

from holdem.core.actions import ActionTaken
from holdem.engine.deck import Deck
from holdem.engine.events import HandEnded
from holdem.engine.hand import HandState
from holdem.session.records import HandRecord


class ReplayMismatchError(AssertionError):
    """재생 결과가 기록과 다르다. 기록이 손상됐거나 엔진 규칙이 바뀐 것이다."""


def replay(record: HandRecord) -> HandState:
    """끝까지 재생한 핸드. `events`를 차례로 보여주면 처음부터 다시 볼 수 있다."""
    hand = HandState(
        [player.starting_stack for player in record.players],
        record.button,
        Deck(record.deck),
        small_blind=record.small_blind,
        big_blind=record.big_blind,
    )
    for decision in record.decisions:
        hand.apply(decision.action.to_action())
    _compare(record, hand)
    return hand


def _compare(record: HandRecord, hand: HandState) -> None:
    ended = hand.events[-1]
    checks = {
        "액션": (
            [d.action for d in record.decisions],
            [event for event in hand.events if isinstance(event, ActionTaken)],
        ),
        "패": ([p.hole_cards for p in record.players], [p.hole_cards for p in hand.players]),
        "보드": (record.board, hand.board),
        "손익": (
            tuple(p.net for p in record.players),
            ended.net if isinstance(ended, HandEnded) else None,
        ),
    }
    different = [name for name, (saved, replayed) in checks.items() if saved != replayed]
    if different:
        raise ReplayMismatchError(f"{record.number}번 핸드 재생이 기록과 다릅니다: {different}")
