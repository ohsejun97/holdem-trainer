"""봇 측정 스크립트가 함께 쓰는 부분. 여러 프로세스로 나눠 돌린다."""

from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace

from holdem.analysis.combos import COMBO_INDEX
from holdem.analysis.strength import board_strength
from holdem.bots.params import BotParams
from holdem.bots.profiles import BotKind
from holdem.bots.rule_bot import RuleBot
from holdem.core.actions import ActionTaken, Street
from holdem.core.cards import Card
from holdem.engine.events import BoardDealt, HoleCardsDealt
from holdem.session.simulation import SimulatedHand, simulate_with_reset
from holdem.session.stats import RAISES, PlayerStats

TARGETS = {
    BotKind.CALLER: (45, 8),
    BotKind.NIT: (18, 10),
    BotKind.MANIAC: (38, 25),
    BotKind.SOLID: (24, 18),
}
WORKERS = 8
CHUNK = 250
HANDS_PER_SEATING = 50
Job = tuple[Mapping[BotKind, BotParams], range, int, bool]


@dataclass
class BotReport:
    stats: PlayerStats = field(default_factory=PlayerStats)
    big_bets: int = 0
    """플랍 이후 팟의 70% 이상으로 벳/레이즈한 횟수."""
    strong_big_bets: int = 0
    """그중 완성된 패가 상위 25%였던 횟수."""
    small_bets: int = 0
    strong_small_bets: int = 0
    tilted_hands: int = 0

    def add(self, hand: SimulatedHand, seat: int) -> None:
        self.stats.add_hand(seat, hand.events, hand.net[seat])
        combo = 0
        board: tuple[Card, ...] = ()
        for event in hand.events:
            if isinstance(event, HoleCardsDealt) and event.seat == seat:
                combo = int(COMBO_INDEX[event.cards])
            elif isinstance(event, BoardDealt):
                board += event.cards
            elif (
                isinstance(event, ActionTaken)
                and event.seat == seat
                and event.street != Street.PREFLOP
                and event.type in RAISES
            ):
                raised_by = event.paid - event.to_call_before
                size = raised_by / (event.pot_before + event.to_call_before)
                strong = bool(board_strength(board).made[combo] >= 0.75)
                if size >= 0.7:
                    self.big_bets += 1
                    self.strong_big_bets += strong
                else:
                    self.small_bets += 1
                    self.strong_small_bets += strong

    def merge(self, other: "BotReport") -> None:
        self.stats.merge(other.stats)
        for name in (
            "big_bets",
            "strong_big_bets",
            "small_bets",
            "strong_small_bets",
            "tilted_hands",
        ):
            setattr(self, name, getattr(self, name) + getattr(other, name))


Reports = dict[BotKind, BotReport]


def run_job(job: Job) -> Reports:
    """다섯 번째 자리(내 자리)는 네 성향이 돌아가며 채우고, 앉는 순서도 계속 바꾼다."""
    profiles, numbers, seed, tilt = job
    kinds = list(BotKind)
    reports = {kind: BotReport() for kind in kinds}
    # 틸트는 핸드 사이에 이어지므로 같은 자리에서 더 오래 친다
    block = CHUNK if tilt else HANDS_PER_SEATING
    for start in range(numbers.start, numbers.stop, block):
        n = start // block
        lineup = [*kinds, kinds[n % 4]]
        step = 1 + n // 4 % 4
        seating = [lineup[i * step % 5] for i in range(5)]
        params = [profiles[k] if tilt else replace(profiles[k], tilt=0.0) for k in seating]
        bots = [RuleBot(k.value, p) for k, p in zip(seating, params, strict=True)]
        for hand in simulate_with_reset(bots, range(start, min(start + block, numbers.stop)), seed):
            for seat, kind in enumerate(seating):
                reports[kind].add(hand, seat)
                reports[kind].tilted_hands += bots[seat].is_tilted
    return reports


def measure(profiles: Mapping[BotKind, BotParams], hands: int, seed: int, *, tilt: bool) -> Reports:
    jobs: list[Job] = [
        (profiles, range(i, min(i + CHUNK, hands)), seed, tilt) for i in range(0, hands, CHUNK)
    ]
    reports = {kind: BotReport() for kind in BotKind}
    with ProcessPoolExecutor(WORKERS) as pool:
        for part in pool.map(run_job, jobs):
            for kind, report in part.items():
                reports[kind].merge(report)
    return reports
