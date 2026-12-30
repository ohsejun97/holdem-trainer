"""힌트와 복기 평가가 쓰는 조회 창구. 결정 당시 내가 알 수 있던 것만 읽는다.

약속이 아니라 DB 연결 자체에 걸린 제한이다. READABLE에 적힌 칸 말고는 어떤 SQL로도 읽을 수
없다. 남의 패와 덱뿐 아니라 시드, 손익, 봇의 성향과 틸트 여부도 막힌다.
"""

import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from holdem.core.actions import ActionTaken
from holdem.core.cards import ALL_CARDS, Card, parse_cards
from holdem.engine.deck import Deck
from holdem.engine.hand import HandState
from holdem.session.records import PanelSnapshot
from holdem.session.view_builder import build_player_view
from holdem.storage.rows import action_from_row, panel_from_row
from holdem.view.player_view import PlayerView

ALLOWED_ACTIONS: Final = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
}
READABLE: Final = {
    "sessions": {"id", "small_blind", "big_blind"},
    "hands": {"id", "session_id", "button", "board"},
    "hand_players": {"hand_id", "seat", "starting_stack"},
    "my_hole_cards": {"hand_id", "seat", "hole_cards"},
    "actions": {
        "hand_id", "step", "seat", "street", "type", "paid", "street_bet", "is_all_in",
        "pot_before", "to_call_before",
    },
    "panel_snapshots": {
        "hand_id", "step", "was_visible", "opponents", "random_equity", "range_equity",
        "required_equity", "categories",
    },
}  # fmt: skip
"""목록에 없으면 모두 금지다. 나중에 칸이 추가돼도 저절로 열리지 않는다."""
MY_CARDS_VIEW: Final = "my_hole_cards"


def _authorize(
    action: int, first: str | None, second: str | None, _database: str | None, source: str | None
) -> int:
    """SQLite가 테이블의 칸을 읽을 때마다 부른다. source는 거쳐 온 뷰의 이름이다."""
    if action not in ALLOWED_ACTIONS:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_READ:
        inside_my_cards_view = source == MY_CARDS_VIEW and first == "hand_players"
        if not inside_my_cards_view and second not in READABLE.get(first or "", set()):
            return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


@dataclass(frozen=True, slots=True)
class PastDecision:
    """내가 내린 결정 하나. 결과(이겼는지, 상대 패가 무엇이었는지)는 일부러 넣지 않는다."""

    hand_id: int
    step: int
    view: PlayerView
    """결정 당시 내가 보던 테이블."""
    action: ActionTaken
    panel: PanelSnapshot | None


class CoachReader:
    def __init__(self, path: Path | str) -> None:
        if not Path(path).exists():
            raise FileNotFoundError(path)
        self._db = sqlite3.connect(path)
        self._db.set_authorizer(_authorize)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._db.close()

    def my_hand_ids(self) -> list[int]:
        return [r[0] for r in self._db.execute("SELECT hand_id FROM my_hole_cards ORDER BY 1")]

    def my_decisions(self, hand_id: int) -> Iterator[PastDecision]:
        """그 핸드에서 내가 내린 결정을 당시의 시점으로 되살린다."""
        mine = self._db.execute(
            "SELECT seat, hole_cards FROM my_hole_cards WHERE hand_id = ?", (hand_id,)
        ).fetchone()
        if mine is None:
            raise KeyError(f"내가 친 핸드가 아닙니다: {hand_id}")
        my_seat, my_cards = mine
        button, small_blind, big_blind, board = self._db.execute(
            "SELECT button, small_blind, big_blind, board"
            " FROM hands JOIN sessions ON sessions.id = session_id WHERE hands.id = ?",
            (hand_id,),
        ).fetchone()
        stacks = [
            row[0]
            for row in self._db.execute(
                "SELECT starting_stack FROM hand_players WHERE hand_id = ? ORDER BY seat",
                (hand_id,),
            )
        ]
        steps = self._db.execute(
            "SELECT seat, street, type, paid, street_bet, is_all_in, pot_before, to_call_before,"
            " was_visible, opponents, random_equity, range_equity, required_equity, categories"
            " FROM actions LEFT JOIN panel_snapshots USING (hand_id, step)"
            " WHERE hand_id = ? ORDER BY step",
            (hand_id,),
        ).fetchall()

        deck = _placeholder_deck(
            len(stacks), button, my_seat, parse_cards(my_cards), parse_cards(board)
        )
        hand = HandState(stacks, button, deck, small_blind=small_blind, big_blind=big_blind)
        for step, row in enumerate(steps):
            action = action_from_row(row[:8])
            if action.seat == my_seat:
                yield PastDecision(
                    hand_id, step, build_player_view(hand), action, panel_from_row(row[8:])
                )
            hand.apply(action.to_action())


def _placeholder_deck(
    players: int, button: int, my_seat: int, my_cards: tuple[Card, ...], board: tuple[Card, ...]
) -> Deck:
    """내 패와 보드만 진짜이고 나머지는 아무 카드로 채운 덱.

    결정 당시의 화면을 되살리는 데 남의 패는 필요 없다.
    """
    place = (my_seat - button - 1) % players
    known = {place: my_cards[0], place + players: my_cards[1]}
    known |= {players * 2 + i: card for i, card in enumerate(board)}
    rest = iter([card for card in ALL_CARDS if card not in known.values()])
    return Deck(known[i] if i in known else next(rest) for i in range(len(ALL_CARDS)))
