"""핸드 하나의 완전한 기록. 이것만 있으면 봇 없이 처음부터 재생할 수 있다."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from holdem.analysis.panel import PanelValues
from holdem.core.actions import ActionTaken
from holdem.core.cards import Card


@dataclass(frozen=True, slots=True)
class BotConfig:
    name: str
    version: str
    parameters: Mapping[str, float]


@dataclass(frozen=True, slots=True)
class PlayerRecord:
    seat: int
    bot: BotConfig | None
    """None이면 사람."""
    starting_stack: int
    rebuy: int
    """이 핸드를 시작하기 전에 리바이한 금액. starting_stack에 포함되어 있다."""
    hole_cards: tuple[Card, ...]
    net: int


@dataclass(frozen=True, slots=True)
class PanelSnapshot:
    values: PanelValues
    was_visible: bool
    """플레이어가 패널을 켜 두고 있었는지."""


@dataclass(frozen=True, slots=True)
class DecisionRecord:
    action: ActionTaken
    is_tilted: bool
    panel: PanelSnapshot | None
    """사람의 결정에만 있다."""


@dataclass(frozen=True, slots=True)
class HandRecord:
    number: int
    button: int
    small_blind: int
    big_blind: int
    deck_seed: int
    deck: tuple[Card, ...]
    board: tuple[Card, ...]
    players: tuple[PlayerRecord, ...]
    decisions: tuple[DecisionRecord, ...]


class HandRecorder(Protocol):
    def save_hand(self, record: HandRecord) -> None: ...
