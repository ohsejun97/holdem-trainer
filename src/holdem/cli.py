"""UI 없이 쓰는 명령줄 도구.

uv run python -m holdem.cli simulate --hands 10000 --db sim.db
uv run python -m holdem.cli verify --db sim.db
uv run python -m holdem.cli replay --db sim.db --hand 1
"""

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from holdem.bots.profiles import BotKind, create_bot
from holdem.engine.events import HandsRevealed, HoleCardsDealt
from holdem.session.game import SessionConfig
from holdem.session.narration import narrate
from holdem.session.records import HandRecord
from holdem.session.seeds import new_session_seed
from holdem.session.simulation import simulate
from holdem.storage.database import HandStore
from holdem.storage.replay import replay

LINEUP = [BotKind.SOLID, BotKind.CALLER, BotKind.NIT, BotKind.MANIAC, BotKind.SOLID]


def run_simulation(args: argparse.Namespace) -> int:
    seed = new_session_seed() if args.seed is None else args.seed
    config = SessionConfig(reset_stacks=args.reset)
    bots = [create_bot(kind, tilt=not args.no_tilt) for kind in LINEUP]
    began = time.perf_counter()
    with HandStore(args.db) as store:
        recorder = store.begin_session(seed, config, mode="simulation")
        net = [0] * len(bots)
        for hand in simulate(bots, range(args.hands), seed, config, recorder):
            net = [total + result for total, result in zip(net, hand.net, strict=True)]
    print(f"{args.hands:,}핸드 완주, {time.perf_counter() - began:.1f}초, 시드 {seed}")
    for seat, (bot, total) in enumerate(zip(bots, net, strict=True)):
        print(f"  {seat}번 {bot.name}: {total:+,}")
    print(f"  손익 합계: {sum(net)}")
    return 0


def verify(args: argparse.Namespace) -> int:
    """저장된 모든 핸드를 재생해 기록과 같은지 확인한다."""
    began = time.perf_counter()
    with HandStore(args.db) as store:
        ids = store.hand_ids()
        for hand_id in ids:
            replay(store.load_hand(hand_id))
    print(f"{len(ids):,}핸드 재생 결과가 모두 기록과 같습니다. {time.perf_counter() - began:.1f}초")
    return 0


def show_replay(args: argparse.Namespace) -> int:
    with HandStore(args.db) as store:
        record = store.load_hand(args.hand)
    names = player_names(record)
    hand = replay(record)
    revealed = {
        seat for e in hand.events if isinstance(e, HandsRevealed) for seat, _ in e.hands
    } | {p.seat for p in record.players if p.bot is None}
    for event in hand.events:
        if isinstance(event, HoleCardsDealt) and not args.show_all and event.seat not in revealed:
            continue
        line = narrate(event, names)
        if line:
            print(line)
    print("손익: " + ", ".join(f"{names[p.seat]} {p.net:+,}" for p in record.players))
    return 0


def player_names(record: HandRecord) -> list[str]:
    """같은 봇이 둘이면 좌석 번호를 붙여 구별한다."""
    names = [player.bot.name if player.bot else "나" for player in record.players]
    return [f"{n}({seat})" if names.count(n) > 1 else n for seat, n in enumerate(names)]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="holdem.cli", description="홀덤 명령줄 도구")
    commands = parser.add_subparsers(required=True)

    sim = commands.add_parser("simulate", help="봇끼리 치고 기록한다")
    sim.add_argument("--hands", type=int, default=1_000)
    sim.add_argument("--seed", type=int, help="생략하면 새로 만든다")
    sim.add_argument("--reset", action="store_true", help="매 핸드 스택을 5,000으로 되돌린다")
    sim.add_argument("--no-tilt", action="store_true")
    sim.set_defaults(run=run_simulation)

    check = commands.add_parser("verify", help="저장된 모든 핸드를 재생해 확인한다")
    check.set_defaults(run=verify)

    play = commands.add_parser("replay", help="핸드 하나를 글로 재생한다")
    play.add_argument("--hand", type=int, required=True, help="핸드 ID")
    play.add_argument("--show-all", action="store_true", help="공개되지 않은 패도 보여준다")
    play.set_defaults(run=show_replay)

    for command in (sim, check, play):
        command.add_argument("--db", type=Path, required=True)
    args = parser.parse_args(argv)
    return int(args.run(args))


if __name__ == "__main__":
    sys.exit(main())
