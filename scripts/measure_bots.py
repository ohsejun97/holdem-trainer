"""봇 성향 측정 리포트. 틸트를 끈 수치로 합격을 판단하고, 틸트를 켠 수치는 참고로 보여준다.

uv run python scripts/measure_bots.py [핸드 수] [시드]
"""

import sys
import time

import numpy as np
from bot_lab import TARGETS, Reports, measure

from holdem.bots.profiles import PROFILES

LIMIT = 3.0


def percent(part: int, whole: int) -> str:
    return f"{100 * part / whole:3.0f}%" if whole else "  - "


def show(reports: Reports) -> None:
    print("봇      핸드    VPIP(목표)   PFR(목표)  공격지수 벳에폴드  큰벳강패 작은벳강패  BB/100")
    for kind, report in reports.items():
        s = report.stats
        vpip, pfr = TARGETS[kind]
        bb = np.array(s.results) / 50
        rate, error = 100 * bb.mean(), 196 * bb.std() / len(bb) ** 0.5
        print(
            f"{kind.value}  {s.hands:6}  {s.vpip:5.1f} ({vpip})  {s.pfr:5.1f} ({pfr:2})"
            f"  {s.aggression_factor:7.2f}  {s.fold_to_bet:6.0f}%"
            f"  {percent(report.strong_big_bets, report.big_bets):>7}"
            f"  {percent(report.strong_small_bets, report.small_bets):>8}"
            f"  {rate:+6.0f} ±{error:.0f}"
        )


def passes(reports: Reports) -> bool:
    ok = True
    for i, name in enumerate(("vpip", "pfr")):
        measured = {kind: getattr(r.stats, name) for kind, r in reports.items()}
        worst = max(abs(measured[kind] - TARGETS[kind][i]) for kind in TARGETS)
        in_order = sorted(TARGETS, key=lambda k: TARGETS[k][i]) == sorted(
            TARGETS, key=lambda k: measured[k]
        )
        ok &= worst <= LIMIT and in_order
        print(
            f"{name.upper()}: 최대 오차 {worst:.1f}%p, 봇 간 순서 {'일치' if in_order else '다름'}"
        )
    return ok


def main() -> int:
    hands = int(sys.argv[1]) if len(sys.argv) > 1 else 10_000
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 777
    began = time.perf_counter()
    print(f"[틸트 끔] {hands:,}핸드, 시드 {seed}")
    without = measure(PROFILES, hands, seed, tilt=False)
    show(without)
    ok = passes(without)
    print(f"\n[틸트 켬, 참고용] {hands:,}핸드")
    with_tilt = measure(PROFILES, hands, seed, tilt=True)
    show(with_tilt)
    for kind, report in with_tilt.items():
        print(f"  {kind.value}: 틸트 상태 {percent(report.tilted_hands, report.stats.hands)}")
    print(f"\n{'합격' if ok else '불합격'}, {time.perf_counter() - began:.0f}초")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
