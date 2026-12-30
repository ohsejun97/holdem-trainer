"""틸트: 크게 잃은 뒤 한동안 평소보다 많이, 거칠게 친다."""

from dataclasses import replace
from typing import Final

from holdem.bots.params import BotParams
from holdem.view.hand_outcome import HandOutcome

TRIGGER_BB: Final = 40
"""한 핸드에서 이만큼 잃으면 틸트에 들어간다."""
MAX_HANDS: Final = 15


class TiltMeter:
    def __init__(self, params: BotParams) -> None:
        self._length = round(MAX_HANDS * params.tilt)
        self._hands_left = 0

    @property
    def is_tilted(self) -> bool:
        return self._hands_left > 0

    def record(self, outcome: HandOutcome) -> None:
        if outcome.net <= -TRIGGER_BB * outcome.big_blind:
            self._hands_left = self._length
        elif self._hands_left:
            self._hands_left -= 1


def tilted(params: BotParams) -> BotParams:
    t = params.tilt
    return replace(
        params,
        enter_range=min(params.enter_range * (1 + 0.8 * t), 0.95),
        raise_range=min(params.raise_range * (1 + 0.8 * t), 0.9),
        call_raise_range=min(params.call_raise_range * (1 + 0.8 * t), 0.9),
        reraise_range=min(params.reraise_range * (1 + t), 0.5),
        aggression=min(params.aggression + 0.3 * t, 1.0),
        stickiness=params.stickiness + 0.10 * t,
        bluff=min(params.bluff + 0.3 * t, 1.0),
        mistake=params.mistake * (1 + t),
    )
