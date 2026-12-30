"""한 라운드의 베팅 규칙: 차례, 콜 금액, 최소 레이즈, 레이즈 권한."""

from collections.abc import Sequence

from holdem.core.actions import Action, ActionType, LegalActions
from holdem.engine.player import PlayerState


class IllegalActionError(ValueError):
    """규칙에 맞지 않는 액션. 이 오류가 나면 상태는 바뀌지 않는다."""


class BettingRound:
    def __init__(
        self, players: Sequence[PlayerState], *, big_blind: int, current_bet: int = 0
    ) -> None:
        self._players = players
        self.current_bet = current_bet
        self.min_raise = big_blind
        """다음 레이즈가 최소한 올려야 하는 폭."""
        self._bet_when_acted: dict[int, int] = {}
        """좌석별로 마지막 액션 직후의 최고 벳. 없으면 이번 라운드에 아직 액션하지 않았다."""

    def next_to_act(self, after: int) -> int | None:
        """after 좌석의 왼쪽부터 돌며 다음 차례를 찾는다. 없으면 라운드가 끝난 것이다."""
        count = len(self._players)
        for offset in range(1, count + 1):
            player = self._players[(after + offset) % count]
            if self._needs_action(player):
                return player.seat
        return None

    def legal_actions(self, seat: int) -> LegalActions:
        player = self._players[seat]
        owed = self._owed(player)
        max_raise_to = player.street_bet + player.stack
        can_raise = (
            self._has_opponent_to_bet_against(player)
            and self._raise_is_open(seat)
            and player.stack > owed
        )
        raise_type = ActionType.BET if self.current_bet == 0 else ActionType.RAISE
        return LegalActions(
            to_call=min(owed, player.stack),
            raise_type=raise_type if can_raise else None,
            min_raise_to=min(self.current_bet + self.min_raise, max_raise_to),
            max_raise_to=max_raise_to,
            call_is_all_in=0 < player.stack <= owed,
        )

    def apply(self, seat: int, action: Action) -> int:
        """액션을 반영하고 새로 낸 칩을 돌려준다."""
        legal = self.legal_actions(seat)
        if not legal.allows(action):
            raise IllegalActionError(f"{seat}번 좌석은 {action}을 할 수 없습니다: {legal}")

        player = self._players[seat]
        paid = 0
        match action.type:
            case ActionType.FOLD:
                player.folded = True
            case ActionType.CALL:
                paid = player.commit(legal.to_call)
            case ActionType.BET | ActionType.RAISE:
                paid = player.commit(action.to - player.street_bet)
                raised_by = action.to - self.current_bet
                # 최소 폭에 못 미치는 올인은 최고 벳만 올리고 최소 레이즈 폭은 그대로 둔다
                self.min_raise = max(self.min_raise, raised_by)
                self.current_bet = action.to
        self._bet_when_acted[seat] = self.current_bet
        return paid

    def _needs_action(self, player: PlayerState) -> bool:
        if not player.can_act:
            return False
        if not self._has_opponent_to_bet_against(player):
            # 나머지가 모두 올인이면 콜할 금액이 있을 때만 결정할 것이 있다
            return self._owed(player) > 0
        return player.seat not in self._bet_when_acted or player.street_bet < self.current_bet

    def _owed(self, player: PlayerState) -> int:
        """스택과 상관없이 맞춰야 하는 금액."""
        target = self.current_bet
        if not self._has_opponent_to_bet_against(player):
            # 상대가 모두 올인이면 상대가 실제로 낸 만큼만 맞추면 된다.
            # BB가 스택이 모자라 50보다 적게 낸 경우에만 current_bet과 달라진다.
            target = max(p.street_bet for p in self._opponents(player))
        return max(0, target - player.street_bet)

    def _raise_is_open(self, seat: int) -> bool:
        """아직 액션하지 않았거나, 내 액션 뒤로 최소 레이즈 폭 이상 올랐으면 레이즈할 수 있다.

        늘어난 금액의 합으로 판단하므로 짧은 올인이 여러 번 쌓인 경우도 처리된다.
        """
        if seat not in self._bet_when_acted:
            return True
        return self.current_bet - self._bet_when_acted[seat] >= self.min_raise

    def _opponents(self, player: PlayerState) -> list[PlayerState]:
        return [p for p in self._players if p is not player and not p.folded]

    def _has_opponent_to_bet_against(self, player: PlayerState) -> bool:
        return any(p.can_act for p in self._opponents(player))
