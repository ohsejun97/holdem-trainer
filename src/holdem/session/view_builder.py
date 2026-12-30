"""전체 상태에서 한 사람이 볼 수 있는 것만 골라 PlayerView를 만든다.

비공개 정보가 밖으로 나가는 유일한 통로이므로, 정보 차단을 확인할 때는 이 파일을 보면 된다.
"""

from holdem.core.actions import ActionTaken
from holdem.core.positions import position_of
from holdem.engine.hand import HandState
from holdem.engine.player import PlayerState
from holdem.view.player_view import PlayerView, SeatStatus, SeatView


def build_player_view(hand: HandState) -> PlayerView:
    """지금 결정할 차례인 플레이어의 시점."""
    if hand.current_actor is None:
        raise ValueError("끝난 핸드에는 결정할 사람이 없습니다")
    me = hand.players[hand.current_actor]
    legal = hand.legal_actions()
    # 상대가 나보다 많이 냈어도, 내가 콜한 만큼까지만 겨룰 수 있다
    my_limit = me.total_committed + legal.to_call
    return PlayerView(
        my_seat=me.seat,
        hole_cards=me.hole_cards,
        street=hand.street,
        board=hand.board,
        button_seat=hand.button,
        small_blind=hand.small_blind,
        big_blind=hand.big_blind,
        seats=tuple(_seat_view(hand, player) for player in hand.players),
        pot=hand.pot,
        contestable_pot=sum(min(p.total_committed, my_limit) for p in hand.players),
        current_bet=hand.betting.current_bet,
        legal=legal,
        actions=tuple(event for event in hand.events if isinstance(event, ActionTaken)),
    )


def _seat_view(hand: HandState, player: PlayerState) -> SeatView:
    if player.folded:
        status = SeatStatus.FOLDED
    elif player.is_all_in:
        status = SeatStatus.ALL_IN
    else:
        status = SeatStatus.ACTIVE
    return SeatView(
        seat=player.seat,
        position=position_of(player.seat, hand.button, len(hand.players)),
        stack=player.stack,
        street_bet=player.street_bet,
        total_committed=player.total_committed,
        status=status,
    )
