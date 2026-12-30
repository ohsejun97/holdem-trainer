"""핸드 하나의 진행. 전체 상태(모든 패와 덱)를 가진 유일한 곳이다."""

from collections.abc import Sequence

from holdem.core.actions import Action, ActionTaken, LegalActions, Street
from holdem.core.cards import Card
from holdem.core.hand_rank import evaluate
from holdem.engine.betting import BettingRound, IllegalActionError
from holdem.engine.deck import Deck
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
from holdem.engine.player import PlayerState
from holdem.engine.pots import build_pots, split_pot, uncalled_bet

CARDS_PER_STREET = {Street.FLOP: 3, Street.TURN: 1, Street.RIVER: 1}


class ChipMismatchError(AssertionError):
    """칩 총합이 달라졌다. 엔진 버그이므로 바로 멈춘다."""


class HandState:
    """액션을 하나씩 받아 진행하는 상태 기계.

    만들면 블라인드와 패 배분까지 끝나고, `apply`를 부를 때마다 다음 결정이 필요한
    곳까지 진행한다. 난수를 쓰지 않으므로 같은 덱과 같은 액션이면 결과도 같다.
    """

    def __init__(
        self,
        stacks: Sequence[int],
        button: int,
        deck: Deck,
        *,
        small_blind: int = 25,
        big_blind: int = 50,
    ) -> None:
        if len(stacks) < 2:
            raise ValueError("두 명 이상이어야 합니다")
        if any(stack <= 0 for stack in stacks):
            raise ValueError("칩이 없는 좌석이 있습니다. 먼저 리바이해야 합니다")
        if not 0 <= button < len(stacks):
            raise ValueError(f"버튼 위치가 잘못됐습니다: {button}")

        self.players = [PlayerState(seat, stack) for seat, stack in enumerate(stacks)]
        self.button = button
        self.small_blind = small_blind
        self.big_blind = big_blind
        self.street = Street.PREFLOP
        self.board: tuple[Card, ...] = ()
        self.current_actor: int | None = None
        """액션할 좌석. 핸드가 끝나면 None."""
        self.events: list[Event] = []

        self._deck = deck
        self._starting_stacks = tuple(stacks)
        self._revealed = False

        self.events.append(HandStarted(button, self._starting_stacks))
        big_blind_seat = self._post_blinds()
        self._deal_hole_cards()
        self.betting = BettingRound(self.players, big_blind=big_blind, current_bet=big_blind)
        self._advance(after=big_blind_seat)
        self._check_chips()

    @property
    def is_complete(self) -> bool:
        return self.current_actor is None

    @property
    def deck_order(self) -> tuple[Card, ...]:
        """섞인 덱 전체. 기록용이며 플레이어에게 넘기면 안 된다."""
        return self._deck.order

    @property
    def pot(self) -> int:
        """이번 라운드에 나온 벳까지 포함한 팟."""
        return sum(player.total_committed for player in self.players)

    def legal_actions(self) -> LegalActions:
        return self.betting.legal_actions(self._require_actor())

    def apply(self, action: Action) -> list[Event]:
        """현재 차례의 액션을 반영하고, 새로 일어난 일을 돌려준다."""
        seat = self._require_actor()
        first_new = len(self.events)
        pot_before = self.pot
        to_call_before = self.betting.legal_actions(seat).to_call
        paid = self.betting.apply(seat, action)

        player = self.players[seat]
        self.events.append(
            ActionTaken(
                seat=seat,
                street=self.street,
                type=action.type,
                paid=paid,
                street_bet=player.street_bet,
                is_all_in=player.is_all_in,
                pot_before=pot_before,
                to_call_before=to_call_before,
            )
        )
        self._advance(after=seat)
        self._check_chips()
        return self.events[first_new:]

    def _require_actor(self) -> int:
        if self.current_actor is None:
            raise IllegalActionError("이미 끝난 핸드입니다")
        return self.current_actor

    def _seats_from(self, start: int) -> list[int]:
        count = len(self.players)
        return [(start + offset) % count for offset in range(count)]

    def _live(self) -> list[PlayerState]:
        return [player for player in self.players if not player.folded]

    # --- 시작 ---

    def _post_blinds(self) -> int:
        """블라인드를 내고 BB 좌석을 돌려준다. 두 명이면 버튼이 SB다."""
        order = self._seats_from(self.button if len(self.players) == 2 else self.button + 1)
        for seat, amount in zip(order, (self.small_blind, self.big_blind), strict=False):
            paid = self.players[seat].commit(amount)
            self.events.append(BlindPosted(seat, paid, is_big_blind=seat == order[1]))
        return order[1]

    def _deal_hole_cards(self) -> None:
        """버튼 왼쪽부터 한 장씩 두 바퀴 돌린다."""
        order = self._seats_from(self.button + 1)
        first, second = self._deck.deal(len(order)), self._deck.deal(len(order))
        for seat, *cards in zip(order, first, second, strict=True):
            self.players[seat].hole_cards = tuple(cards)
            self.events.append(HoleCardsDealt(seat, tuple(cards)))

    # --- 진행 ---

    def _advance(self, after: int) -> None:
        """다음 결정이 필요한 곳이나 핸드의 끝까지 진행한다."""
        while True:
            if len(self._live()) == 1:
                return self._finish_without_showdown()

            self.current_actor = self.betting.next_to_act(after)
            if self.current_actor is not None:
                return None

            self._return_uncalled_bet()
            if self.street == Street.RIVER:
                return self._finish_at_showdown()
            if sum(player.can_act for player in self.players) <= 1:
                self._reveal_hands()  # 더 베팅할 수 없으니 패를 열고 남은 보드를 깐다
            self._deal_next_street()
            after = self.button

    def _deal_next_street(self) -> None:
        self.street = Street(self.street + 1)
        cards = self._deck.deal(CARDS_PER_STREET[self.street])
        self.board += cards
        self.events.append(BoardDealt(self.street, cards))
        for player in self.players:
            player.street_bet = 0
        self.betting = BettingRound(self.players, big_blind=self.big_blind)

    # --- 종료 ---

    def _return_uncalled_bet(self) -> None:
        extra = uncalled_bet({p.seat: p.total_committed for p in self.players})
        if extra is not None:
            seat, amount = extra
            self.players[seat].take_back(amount)
            self.events.append(UncalledBetReturned(seat, amount))

    def _reveal_hands(self) -> None:
        if not self._revealed:
            self._revealed = True
            self.events.append(HandsRevealed(tuple((p.seat, p.hole_cards) for p in self._live())))

    def _finish_without_showdown(self) -> None:
        self._return_uncalled_bet()
        winner = self._live()[0]
        self._pay_pots({winner.seat: 0})

    def _finish_at_showdown(self) -> None:
        self._reveal_hands()
        self._pay_pots({p.seat: evaluate(p.hole_cards + self.board) for p in self._live()})

    def _pay_pots(self, scores: dict[int, int]) -> None:
        committed = {p.seat: p.total_committed for p in self.players}
        odd_chip_order = self._seats_from(self.button + 1)
        for player in self.players:
            player.street_bet = player.total_committed = 0
        for index, pot in enumerate(build_pots(committed, list(scores))):
            shares = split_pot(pot, scores, odd_chip_order)
            for seat, chips in shares.items():
                self.players[seat].stack += chips
            self.events.append(PotAwarded(index, pot.amount, tuple(shares.items())))

        self.current_actor = None
        stacks = tuple(player.stack for player in self.players)
        net = tuple(e - s for e, s in zip(stacks, self._starting_stacks, strict=True))
        self.events.append(HandEnded(stacks, net))

    def _check_chips(self) -> None:
        total = sum(player.stack for player in self.players) + self.pot
        if total != sum(self._starting_stacks):
            raise ChipMismatchError(f"칩 총합 {sum(self._starting_stacks)} → {total}")
