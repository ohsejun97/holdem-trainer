"""딜러의 진행 멘트. UI와 명령줄 재생이 같은 문장을 쓴다."""

from collections.abc import Sequence

from holdem.core.actions import ActionTaken, ActionType, Street
from holdem.core.cards import format_cards
from holdem.engine.events import (
    BlindPosted,
    BoardDealt,
    Event,
    HandEnded,
    HandsRevealed,
    HandStarted,
    HoleCardsDealt,
    PotAwarded,
    UncalledBetReturned,
)

STREET_NAMES = {
    Street.PREFLOP: "프리플랍",
    Street.FLOP: "플랍",
    Street.TURN: "턴",
    Street.RIVER: "리버",
}


def narrate(event: Event, names: Sequence[str]) -> str | None:
    """이벤트를 한 문장으로 바꾼다. 말할 것이 없으면 None."""
    match event:
        case HandStarted():
            return f"새 핸드를 시작합니다. 버튼은 {names[event.button]}입니다."
        case BlindPosted():
            blind = "빅 블라인드" if event.is_big_blind else "스몰 블라인드"
            return f"{names[event.seat]}: {blind} {event.amount:,}"
        case HoleCardsDealt():
            return f"{names[event.seat]}의 패: {format_cards(event.cards)}"
        case BoardDealt():
            return f"{STREET_NAMES[event.street]}: {format_cards(event.cards)}"
        case ActionTaken():
            return f"{names[event.seat]}: {_describe_action(event)}"
        case UncalledBetReturned():
            return f"콜되지 않은 {event.amount:,}을 {names[event.seat]}에게 돌려줍니다."
        case HandsRevealed():
            shown = ", ".join(f"{names[s]} {format_cards(cards)}" for s, cards in event.hands)
            return f"패를 공개합니다. {shown}"
        case PotAwarded():
            pot = "팟" if event.index == 0 else f"사이드팟 {event.index}"
            shares = ", ".join(f"{names[seat]} {chips:,}" for seat, chips in event.shares)
            return f"{pot} {event.amount:,}: {shares}"
        case HandEnded():
            return None


def _describe_action(action: ActionTaken) -> str:
    text = {
        ActionType.FOLD: "폴드",
        ActionType.CHECK: "체크",
        ActionType.CALL: f"콜 {action.paid:,}",
        ActionType.BET: f"벳 {action.street_bet:,}",
        ActionType.RAISE: f"레이즈 {action.street_bet:,}",
    }[action.type]
    return f"{text} (올인)" if action.is_all_in and action.paid else text
