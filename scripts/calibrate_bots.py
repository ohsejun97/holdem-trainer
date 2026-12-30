"""프리플랍 범위를 VPIP/PFR 목표에 맞춘다. 틸트는 끄고 매 핸드 스택을 되돌린다.

측정값이 목표보다 낮으면 범위를 그 비율만큼 넓히는 일을 반복한다. 네 봇이 서로의 수치에
영향을 주므로 한꺼번에 맞춘다. 나온 값을 bots/profiles.py에 옮겨 적는다.

    uv run python scripts/calibrate_bots.py
"""

from dataclasses import replace

from bot_lab import TARGETS, measure

from holdem.bots.profiles import PROFILES

ROUNDS = 8
HANDS = 4_000


def main() -> None:
    profiles = dict(PROFILES)
    for round_number in range(ROUNDS):
        reports = measure(profiles, HANDS, seed=1_000 + round_number, tilt=False)
        totals = {kind: report.stats for kind, report in reports.items()}
        print(
            f"{round_number}: "
            + ", ".join(f"{k.value} {s.vpip:.1f}/{s.pfr:.1f}" for k, s in totals.items())
        )
        for kind, (vpip, pfr) in TARGETS.items():
            enter = (vpip / totals[kind].vpip) ** 0.8
            raising = (pfr / totals[kind].pfr) ** 0.8
            p = profiles[kind]
            profiles[kind] = replace(
                p,
                enter_range=min(p.enter_range * enter, 0.95),
                call_raise_range=min(p.call_raise_range * enter, 0.95),
                raise_range=min(p.raise_range * raising, 0.95),
                reraise_range=p.reraise_range * raising,
            )
    for kind, p in profiles.items():
        print(
            f"{kind.value}: enter {p.enter_range:.3f} raise {p.raise_range:.3f} "
            f"call_raise {p.call_raise_range:.3f} reraise {p.reraise_range:.3f}"
        )


if __name__ == "__main__":
    main()
