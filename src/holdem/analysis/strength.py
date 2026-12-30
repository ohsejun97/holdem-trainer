"""패 1,326가지의 상대적 세기. 범위 추정과 봇이 함께 쓴다."""

from dataclasses import dataclass
from functools import lru_cache
from typing import Final

import numpy as np

from holdem.analysis.combos import (
    COMBO_CLASSES,
    COMBO_COUNT,
    COMBOS,
    FloatArray,
    IntArray,
    available,
)
from holdem.analysis.preflop_table import PREFLOP_ORDER
from holdem.core.cards import Card
from holdem.core.fast_eval import evaluate_batch, straight_high


def _preflop_top_percent() -> FloatArray:
    """상위 몇 %에 드는 패인지. AA가 0에 가깝고 32o가 1에 가깝다."""
    order = {name: i for i, name in enumerate(PREFLOP_ORDER)}
    ranks = np.array([order[name] for name in COMBO_CLASSES])
    counts = np.bincount(ranks, minlength=len(order))
    middle = (np.cumsum(counts) - counts / 2) / COMBO_COUNT
    result: FloatArray = middle[ranks]
    return result


PREFLOP_TOP: Final = _preflop_top_percent()


def _straight_out_ranks(mask: int) -> int:
    """한 장만 더 오면 (더 높은) 스트레이트가 되는 숫자의 개수."""
    now = straight_high(mask)
    return sum(straight_high(mask | 1 << rank) > now for rank in range(13) if not mask >> rank & 1)


_STRAIGHT_OUT_RANKS: Final[IntArray] = np.array(
    [_straight_out_ranks(mask) for mask in range(1 << 13)], dtype=np.int32
)


@dataclass(frozen=True, slots=True)
class BoardStrength:
    made: FloatArray
    """지금 완성된 패의 순위. 0이 가장 약하고 1이 가장 강하다."""
    flush_draw: FloatArray
    """플러시까지 한 장 남았으면 1."""
    straight_ranks: IntArray
    """스트레이트를 완성하는 숫자의 개수. 양방이면 2, 가운데 하나면 1."""
    draw_equity: FloatArray
    """드로우가 완성될 대략의 확률. 아웃츠 한 장을 플랍 4%, 턴 2%로 센다."""


@lru_cache(maxsize=512)
def board_strength(board: tuple[Card, ...]) -> BoardStrength:
    """이 보드에서 모든 패의 세기. 보드에만 달린 값이라 저장해 두고 다시 쓴다."""
    free = available(board)
    combos = COMBOS[free]
    board_row = np.tile(np.array(board, dtype=np.int32), (len(combos), 1))
    scores = evaluate_batch(np.concatenate([combos, board_row], axis=1))
    ordered = np.sort(scores)
    below = np.searchsorted(ordered, scores, side="left")
    up_to = np.searchsorted(ordered, scores, side="right")

    made = np.zeros(COMBO_COUNT)
    made[free] = (below + up_to) / (2 * len(scores))

    flush_draw = np.zeros(COMBO_COUNT)
    straight_ranks = np.zeros(COMBO_COUNT, dtype=np.int32)
    if len(board) < 5:
        flush_draw = _flush_draws(board) * free
        straight_ranks = _straight_draws(board) * free
    outs = flush_draw * 9 + straight_ranks * np.where(flush_draw > 0, 3, 4)
    per_out = {3: 0.04, 4: 0.02}.get(len(board), 0.0)
    result = BoardStrength(made, flush_draw, straight_ranks, np.minimum(outs * per_out, 0.6))
    for array in (made, flush_draw, straight_ranks, result.draw_equity):
        array.setflags(write=False)  # 여러 곳에서 함께 쓰므로 실수로 바꾸지 못하게 한다
    return result


def _flush_draws(board: tuple[Card, ...]) -> FloatArray:
    draws = np.zeros(COMBO_COUNT)
    for suit in range(4):
        mine = np.count_nonzero(suit == COMBOS % 4, axis=1)
        on_board = sum(card.suit == suit for card in board)
        draws += (mine > 0) & (mine + on_board == 4)
    return draws


def _straight_draws(board: tuple[Card, ...]) -> IntArray:
    """보드만으로 생기는 드로우는 모두가 함께 가지므로 뺀다."""
    board_mask = 0
    for card in board:
        board_mask |= 1 << (card.rank - 2)
    masks = board_mask | np.left_shift(1, COMBOS[:, 0] // 4) | np.left_shift(1, COMBOS[:, 1] // 4)
    result: IntArray = np.maximum(_STRAIGHT_OUT_RANKS[masks] - _STRAIGHT_OUT_RANKS[board_mask], 0)
    return result
