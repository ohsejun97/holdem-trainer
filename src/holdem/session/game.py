"""여러 핸드를 이어 가는 게임 진행. UI와 시뮬레이션이 함께 쓴다.

    start_hand() → (봇 차례면 play_bot(), 내 차례면 submit()) 반복 → 핸드 끝 → start_hand()

엔진처럼 스스로 기다리거나 반복하지 않는다. 언제 다음으로 넘어갈지는 부르는 쪽이 정한다.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from holdem.analysis.panel import compute_panel
from holdem.bots.base import Bot
from holdem.core.actions import Action, ActionTaken
from holdem.engine.deck import Deck
from holdem.engine.events import Event, is_visible_to
from holdem.engine.hand import ChipMismatchError, HandState
from holdem.session.records import (
    BotConfig,
    DecisionRecord,
    HandRecord,
    HandRecorder,
    PanelSnapshot,
    PlayerRecord,
)
from holdem.session.seeds import SeedSource
from holdem.session.view_builder import build_player_view
from holdem.view.hand_outcome import HandOutcome
from holdem.view.player_view import PlayerView


@dataclass(frozen=True, slots=True)
class SessionConfig:
    small_blind: int = 25
    big_blind: int = 50
    starting_stack: int = 5000
    reset_stacks: bool = False
    """True면 매 핸드 시작 스택으로 되돌린다(봇 측정용). 실제 플레이는 파산할 때만 리바이한다."""
    shuffle_bots: bool = False
    """True면 매 핸드 어느 자리에서 어떤 봇이 칠지 섞는다. 칩은 자리에 남는다.

    칩이 봇을 따라가면 스택 크기로 누가 어디로 옮겼는지 알 수 있다.
    """


class GameSession:
    def __init__(
        self,
        players: Sequence[Bot | None],
        session_seed: int,
        config: SessionConfig | None = None,
        *,
        recorder: HandRecorder | None = None,
        first_hand: int = 0,
    ) -> None:
        """players는 좌석 순서이고 None이 사람이다. 사람은 한 명까지 앉을 수 있다."""
        humans = [seat for seat, bot in enumerate(players) if bot is None]
        if len(humans) > 1:
            raise ValueError("사람은 한 명만 앉을 수 있습니다")
        self.config = config or SessionConfig()
        self.human_seat: int | None = humans[0] if humans else None
        self.stacks = [self.config.starting_stack] * len(players)
        self.rebuys: tuple[int, ...] = (0,) * len(players)
        """이번 핸드 전에 좌석별로 리바이한 금액."""
        self.total_rebuys = [0] * len(players)
        self.hand_number = first_hand - 1

        self._lineup = tuple(players)
        self._players = self._lineup
        """이번 핸드의 좌석 순서. 봇을 섞으면 핸드마다 달라진다."""
        self._seeds = SeedSource(session_seed)
        self.delay_rng = self._seeds.delay_rng(first_hand)
        """봇이 생각하는 시간을 정하는 난수. 봇의 결정과 분리되어 있다."""
        self._recorder = recorder
        self._hand: HandState | None = None
        self._bot_rngs: list[np.random.Generator] = []
        self._decisions: list[DecisionRecord] = []

    # --- 상태 ---

    @property
    def current_actor(self) -> int | None:
        return self._hand.current_actor if self._hand else None

    @property
    def is_human_turn(self) -> bool:
        return self.current_actor is not None and self.current_actor == self.human_seat

    def human_view(self) -> PlayerView:
        """내 차례일 때 내가 보는 테이블."""
        if not self.is_human_turn:
            raise ValueError("사람 차례가 아닙니다")
        return build_player_view(self._require_hand())

    def panel_rng(self) -> np.random.Generator:
        """이번 결정의 승률 패널용 난수. 몇 번을 불러도 같은 값에서 시작한다."""
        return self._seeds.equity_rng(self.hand_number, len(self._decisions))

    # --- 진행 ---

    def start_hand(self) -> list[Event]:
        if self.current_actor is not None:
            raise ValueError("진행 중인 핸드가 끝나지 않았습니다")
        self._refill_stacks()
        self.hand_number += 1
        if self.config.shuffle_bots:
            self._players = self._shuffled_players()
        self._decisions = []
        self.delay_rng = self._seeds.delay_rng(self.hand_number)
        self._bot_rngs = [
            self._seeds.bot_rng(self.hand_number, seat) for seat in range(len(self._players))
        ]
        self._hand = HandState(
            self.stacks,
            self.hand_number % len(self._players),
            Deck.shuffled(self._seeds.deck_rng(self.hand_number)),
            small_blind=self.config.small_blind,
            big_blind=self.config.big_blind,
        )
        return self._after_events(self._hand.events)

    def play_bot(self) -> list[Event]:
        """현재 차례인 봇이 한 번 액션한다."""
        hand = self._require_hand()
        seat = hand.current_actor
        bot = self._players[seat] if seat is not None else None
        if seat is None or bot is None:
            raise ValueError("봇 차례가 아닙니다")
        action = bot.decide(build_player_view(hand), self._bot_rngs[seat])
        return self._apply(action, is_tilted=bot.is_tilted, panel=None)

    def submit(self, action: Action, panel: PanelSnapshot | None = None) -> list[Event]:
        """사람의 액션. 패널 계산이 끝나기 전에 액션했으면 여기서 같은 값을 계산해 남긴다."""
        view = self.human_view()
        if not view.legal.allows(action):
            # 기록을 남기기 전에 거른다. 엔진이 알맞은 오류를 낸다
            self._require_hand().apply(action)
        if panel is None:
            panel = PanelSnapshot(compute_panel(view, self.panel_rng()), was_visible=False)
        return self._apply(action, is_tilted=False, panel=panel)

    def _apply(
        self, action: Action, *, is_tilted: bool, panel: PanelSnapshot | None
    ) -> list[Event]:
        events = self._require_hand().apply(action)
        taken = events[0]
        assert isinstance(taken, ActionTaken)
        self._decisions.append(DecisionRecord(taken, is_tilted, panel))
        return self._after_events(events)

    def _after_events(self, events: Sequence[Event]) -> list[Event]:
        """핸드가 끝났으면 정리하고, 사람이 있으면 볼 수 있는 이벤트만 돌려준다."""
        hand = self._require_hand()
        if hand.is_complete:
            self._finish(hand)
        if self.human_seat is None:
            return list(events)
        return [event for event in events if is_visible_to(event, self.human_seat)]

    def _finish(self, hand: HandState) -> None:
        before = self.stacks
        self.stacks = [player.stack for player in hand.players]
        self._check_total_chips()
        net = [after - start for after, start in zip(self.stacks, before, strict=True)]
        if self._recorder:
            self._recorder.save_hand(self._make_record(hand, before, net))
        for bot, result in zip(self._players, net, strict=True):
            if bot is not None:
                bot.on_hand_end(HandOutcome(result, self.config.big_blind))

    def _shuffled_players(self) -> tuple[Bot | None, ...]:
        """사람은 제자리에 두고 봇끼리만 섞는다."""
        bots = [bot for bot in self._lineup if bot is not None]
        self._seeds.seating_rng(self.hand_number).shuffle(bots)
        remaining = iter(bots)
        return tuple(None if bot is None else next(remaining) for bot in self._lineup)

    def _refill_stacks(self) -> None:
        start = self.config.starting_stack
        if self.config.reset_stacks:
            self.stacks = [start] * len(self._players)
            return
        self.rebuys = tuple(start if stack == 0 else 0 for stack in self.stacks)
        self.stacks = [stack + rebuy for stack, rebuy in zip(self.stacks, self.rebuys, strict=True)]
        self.total_rebuys = [
            total + rebuy for total, rebuy in zip(self.total_rebuys, self.rebuys, strict=True)
        ]

    def _check_total_chips(self) -> None:
        """세션 전체에서 칩은 처음 나눠준 것과 리바이한 것뿐이다."""
        expected = self.config.starting_stack * len(self._players) + sum(self.total_rebuys)
        if sum(self.stacks) != expected:
            raise ChipMismatchError(f"세션 칩 총합이 {expected}이어야 하는데 {sum(self.stacks)}")

    def _make_record(self, hand: HandState, before: list[int], net: list[int]) -> HandRecord:
        return HandRecord(
            number=self.hand_number,
            button=hand.button,
            small_blind=hand.small_blind,
            big_blind=hand.big_blind,
            deck_seed=self._seeds.deck_seed(self.hand_number),
            deck=hand.deck_order,
            board=hand.board,
            players=tuple(
                PlayerRecord(
                    seat=seat,
                    bot=BotConfig(bot.name, bot.version, dict(bot.parameters)) if bot else None,
                    starting_stack=before[seat],
                    rebuy=self.rebuys[seat],
                    hole_cards=hand.players[seat].hole_cards,
                    net=net[seat],
                )
                for seat, bot in enumerate(self._players)
            ),
            decisions=tuple(self._decisions),
        )

    def _require_hand(self) -> HandState:
        if self._hand is None:
            raise ValueError("아직 시작한 핸드가 없습니다")
        return self._hand
