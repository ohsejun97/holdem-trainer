"""봇 없이 계산 비용만 재서 10,000핸드 시간을 예상한다.

모든 결정(프리플랍 포함)에서 View 생성, 범위 추정, 몬테카를로를 한 번씩 하는 임시 정책으로 친다.
실제 봇은 프리플랍에서 순위표만 쓸 계획이라 이보다 가벼울 것이다.

    uv run python scripts/benchmark_analysis.py [핸드 수] [반복 횟수]
"""

import sys
import time

from holdem.analysis.equity import equity
from holdem.analysis.ranges import estimate_ranges
from holdem.core.actions import Action
from holdem.engine.deck import Deck
from holdem.engine.hand import HandState
from holdem.session.seeds import SeedSource
from holdem.session.view_builder import build_player_view


def main() -> None:
    hands = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    iterations = int(sys.argv[2]) if len(sys.argv) > 2 else 500
    seeds = SeedSource(2026)
    spent = {"View 생성": 0.0, "범위 추정": 0.0, "몬테카를로": 0.0}
    decisions = 0
    began = time.perf_counter()
    for number in range(hands):
        hand = HandState([5000] * 5, number % 5, Deck.shuffled(seeds.deck_rng(number)))
        rng = seeds.bot_rng(number, 0)
        while not hand.is_complete:
            t0 = time.perf_counter()
            view = build_player_view(hand)
            t1 = time.perf_counter()
            ranges = estimate_ranges(view)
            t2 = time.perf_counter()
            share = equity(view.hole_cards, view.board, list(ranges.values()), iterations, rng)
            t3 = time.perf_counter()
            for name, seconds in zip(spent, (t1 - t0, t2 - t1, t3 - t2), strict=True):
                spent[name] += seconds
            decisions += 1

            legal = view.legal
            if legal.can_raise and share > 0.6 and rng.random() < 0.5:
                target = view.current_bet + max((view.pot + legal.to_call) * 6 // 10, 1)
                hand.apply(
                    legal.raise_action(min(max(target, legal.min_raise_to), legal.max_raise_to))
                )
            elif legal.can_check:
                hand.apply(Action.check())
            else:
                worth_it = share >= (view.required_equity or 0)
                hand.apply(Action.call() if worth_it else Action.fold())
    elapsed = time.perf_counter() - began

    print(
        f"{hands}핸드, 반복 {iterations}회: {elapsed:.1f}초, 핸드당 결정 {decisions / hands:.1f}번"
    )
    for name, seconds in spent.items():
        print(f"  {name}: 결정당 {seconds / decisions * 1000:.2f}ms")
    print(f"  10,000핸드 예상(프로세스 1개): {elapsed / hands * 10_000 / 60:.1f}분")


if __name__ == "__main__":
    main()
