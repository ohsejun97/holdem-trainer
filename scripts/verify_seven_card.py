"""7장 조합 133,784,560개를 전부 판정해 알려진 개수와 비교하고 속도를 잰다.

일상 테스트로 돌리기에는 커서 따로 둔다: uv run python scripts/verify_seven_card.py
"""

import sys
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import chain, combinations
from math import comb

import numpy as np

from holdem.core.fast_eval import evaluate_batch
from holdem.core.hand_rank import CATEGORY_SHIFT, HandCategory

WORKERS = 6
CHUNK = 50_000
EXPECTED = {
    HandCategory.HIGH_CARD: 23_294_460,
    HandCategory.PAIR: 58_627_800,
    HandCategory.TWO_PAIR: 31_433_400,
    HandCategory.THREE_OF_A_KIND: 6_461_620,
    HandCategory.STRAIGHT: 6_180_020,
    HandCategory.FLUSH: 4_047_644,
    HandCategory.FULL_HOUSE: 3_473_184,
    HandCategory.FOUR_OF_A_KIND: 224_848,
    HandCategory.STRAIGHT_FLUSH: 41_584,
}

# 사전 순서로 만든 5장 조합. 낮은 카드 k장을 뺀 조합은 항상 이 배열의 뒷부분이다.
FIVES = np.fromiter(
    chain.from_iterable(combinations(range(52), 5)), dtype=np.int32, count=comb(52, 5) * 5
).reshape(-1, 5)


def count_from(first_two: tuple[int, int]) -> tuple[list[int], float]:
    """가장 낮은 두 장이 first_two인 7장 조합의 족보별 개수와 판정에 쓴 시간."""
    first, second = first_two
    rest = FIVES[len(FIVES) - comb(51 - second, 5) :]
    counts = np.zeros(9, dtype=np.int64)
    seconds = 0.0
    for start in range(0, len(rest), CHUNK):
        part = rest[start : start + CHUNK]
        hands = np.empty((len(part), 7), dtype=np.int32)
        hands[:, 0], hands[:, 1], hands[:, 2:] = first, second, part
        began = time.perf_counter()
        scores = evaluate_batch(hands)
        seconds += time.perf_counter() - began
        counts += np.bincount(scores >> CATEGORY_SHIFT, minlength=9)
    return counts.tolist(), seconds


def main() -> int:
    pairs = [(a, b) for a, b in combinations(range(52), 2) if b <= 46]
    began = time.perf_counter()
    with ProcessPoolExecutor(WORKERS) as pool:
        results = list(pool.map(count_from, pairs))
    elapsed = time.perf_counter() - began

    totals = np.sum([counts for counts, _ in results], axis=0)
    evaluating = sum(seconds for _, seconds in results)
    for category, expected in EXPECTED.items():
        mark = "OK" if totals[category] == expected else "불일치"
        print(f"{category.name:<16}{totals[category]:>12,}{expected:>12,}  {mark}")
    print(f"합계 {totals.sum():,}개, {elapsed:.1f}초 (프로세스 {WORKERS}개)")
    print(f"프로세스 하나당 초당 {totals.sum() / evaluating:,.0f}개 판정")
    return 0 if totals.tolist() == [EXPECTED[c] for c in HandCategory] else 1


if __name__ == "__main__":
    sys.exit(main())
