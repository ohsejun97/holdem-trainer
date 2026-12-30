"""모든 봇이 지키는 인터페이스. 새 봇은 이것만 구현하면 바로 바꿔 끼울 수 있다."""

from abc import ABC, abstractmethod
from collections.abc import Mapping

import numpy as np

from holdem.core.actions import Action
from holdem.view.hand_outcome import HandOutcome
from holdem.view.player_view import PlayerView


class Bot(ABC):
    name: str
    version: str

    @abstractmethod
    def decide(self, view: PlayerView, rng: np.random.Generator) -> Action:
        """볼 수 있는 정보와 난수만으로 액션을 정한다. 같은 입력이면 결과도 같아야 한다."""

    def on_hand_end(self, outcome: HandOutcome) -> None:
        """핸드가 끝날 때마다 불린다. 틸트처럼 핸드 사이에 이어지는 상태를 바꾼다."""
        return None

    @property
    def is_tilted(self) -> bool:
        return False

    @property
    def parameters(self) -> Mapping[str, float]:
        """기록용 파라미터."""
        return {}
