"""몬테카를로 승률.

상대 패와 남은 보드를 무작위로 채워 여러 번 겨뤄 보고, 내가 가져갈 팟 지분의 평균을 낸다.
비기면 비긴 사람 수로 나눈 만큼만 센다.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np

from holdem.analysis.combos import (
    CARD_MASKS,
    COMBO_COUNT,
    COMBO_MASKS,
    COMBOS,
    BoolArray,
    FloatArray,
    IntArray,
    available,
    mask_of,
)
from holdem.core.cards import Card
from holdem.core.fast_eval import evaluate_batch

MAX_ROUNDS: Final = 200
FOLDED: Final = -1
"""폴드한 상대의 점수. 어떤 패보다도 낮다."""


@dataclass(frozen=True, slots=True, eq=False)
class OpponentRange:
    weights: FloatArray
    """패 1,326가지를 들고 있을 가능성. 합이 1일 필요는 없다."""
    stay: FloatArray | None = None
    """아직 결정하지 않은 상대가 그 패로 팟에 남을 확률. None이면 항상 남는다."""


RANDOM_OPPONENT: Final = OpponentRange(np.ones(COMBO_COUNT, dtype=np.float64))
"""아무 패나 들고 끝까지 남는 상대."""


def equity(
    hole: Sequence[Card],
    board: Sequence[Card],
    opponents: Sequence[OpponentRange],
    iterations: int,
    rng: np.random.Generator,
) -> float:
    """상대들과 리버까지 갔을 때 내 팟 지분. 상대가 모두 폴드하면 1로 센다."""
    if not opponents:
        return 1.0
    known = [*hole, *board]
    weights = [_without_known_cards(weight, known) for weight in (o.weights for o in opponents)]
    if len(board) == 5:
        return _river_equity(hole, board, opponents, weights, iterations, rng)

    held, runout = sample_deals(mask_of(known), weights, 5 - len(board), iterations, rng)
    full_board = np.concatenate([_repeat(board, iterations), runout], axis=1)
    hands = [np.concatenate([_repeat(hole, iterations), full_board], axis=1)]
    hands += [np.concatenate([COMBOS[index], full_board], axis=1) for index in _columns(held)]
    scores = evaluate_batch(np.concatenate(hands)).reshape(len(hands), iterations)
    return _my_share(scores[0], _apply_folds(scores[1:], held, opponents, rng))


def _river_equity(
    hole: Sequence[Card],
    board: Sequence[Card],
    opponents: Sequence[OpponentRange],
    weights: list[FloatArray],
    iterations: int,
    rng: np.random.Generator,
) -> float:
    """보드가 다 깔렸으면 상대 패의 점수를 미리 구해 두고 찾아 쓴다."""
    mine = int(evaluate_batch(np.array([[*hole, *board]], dtype=np.int32))[0])
    free = available(board)
    combo_scores = np.zeros(COMBO_COUNT, dtype=np.int32)
    combo_scores[free] = evaluate_batch(
        np.concatenate([COMBOS[free], _repeat(board, int(free.sum()))], axis=1)
    )
    if len(weights) == 1:  # 상대가 한 명이면 무작위 추출 없이 정확히 계산한다
        share = (combo_scores < mine) + 0.5 * (combo_scores == mine)
        stay = opponents[0].stay
        if stay is not None:
            share = stay * share + (1 - stay)
        return float(np.average(share, weights=weights[0]))
    held, _ = sample_deals(mask_of([*hole, *board]), weights, 0, iterations, rng)
    others = _apply_folds(np.take(combo_scores, held.T), held, opponents, rng)
    return _my_share(np.full(iterations, mine, dtype=np.int32), others)


def _apply_folds(
    scores: IntArray,
    held: IntArray,
    opponents: Sequence[OpponentRange],
    rng: np.random.Generator,
) -> IntArray:
    """아직 결정하지 않은 상대는 들고 있는 패에 따라 폴드시킨다."""
    result = scores.copy()
    for i, opponent in enumerate(opponents):
        if opponent.stay is not None:
            folds = rng.random(len(held)) >= opponent.stay[held[:, i]]
            result[i, folds] = FOLDED
    return result


def _my_share(mine: IntArray, others: IntArray) -> float:
    best_other = others.max(axis=0)
    tied = (others == mine).sum(axis=0)
    share = np.where(mine > best_other, 1.0, np.where(mine == best_other, 1.0 / (1 + tied), 0.0))
    return float(share.mean())


def sample_deals(
    known_mask: int,
    weights: list[FloatArray],
    board_cards: int,
    count: int,
    rng: np.random.Generator,
) -> tuple[IntArray, IntArray]:
    """상대 패 번호 (count, 상대 수)와 남은 보드 (count, board_cards)를 뽑는다.

    모두 따로 뽑은 뒤 카드가 겹친 경우를 통째로 버린다. 한 명씩 차례로 겹치지 않게 뽑으면
    먼저 뽑힌 사람이 유리해져 결과가 치우친다.
    """
    cumulative = [np.cumsum(weight) for weight in weights]
    deck = np.flatnonzero((CARD_MASKS & known_mask) == 0).astype(np.int32)
    opponent_parts: list[IntArray] = []
    board_parts: list[IntArray] = []
    found, size = 0, count * 2
    for _ in range(MAX_ROUNDS):
        used = np.full(size, known_mask, dtype=np.int64)
        valid: BoolArray = np.ones(size, dtype=np.bool_)
        held = np.empty((size, len(weights)), dtype=np.int32)
        for i, cumsum in enumerate(cumulative):
            index = np.searchsorted(cumsum, rng.random(size) * cumsum[-1], side="right")
            held[:, i] = index
            valid &= (used & COMBO_MASKS[index]) == 0
            used |= COMBO_MASKS[index]
        picks = rng.integers(0, len(deck), size=(size, board_cards))
        board: IntArray = np.take(deck, picks)
        for column in _columns(board):
            valid &= (used & CARD_MASKS[column]) == 0
            used |= CARD_MASKS[column]

        opponent_parts.append(held[valid])
        board_parts.append(board[valid])
        accepted = int(valid.sum())
        found += accepted
        if found >= count:
            return np.concatenate(opponent_parts)[:count], np.concatenate(board_parts)[:count]
        rate = max(accepted / size, 0.02)
        size = int((count - found) / rate * 1.2) + 32
    raise ValueError("상대 범위끼리 카드가 겹쳐 가능한 조합을 찾지 못했습니다")


def _without_known_cards(weights: FloatArray, known: Sequence[Card]) -> FloatArray:
    result: FloatArray = weights * available(known)
    if not result.sum() > 0:
        raise ValueError("상대가 들 수 있는 패가 없습니다")
    return result


def _columns(array: IntArray) -> list[IntArray]:
    return [array[:, i] for i in range(array.shape[1])]


def _repeat(cards: Sequence[Card], count: int) -> IntArray:
    return np.tile(np.array(cards, dtype=np.int32), (count, 1))
