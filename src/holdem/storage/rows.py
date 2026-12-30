"""DB의 한 줄을 객체로 바꾸는 함수. 저장소와 복기용 조회가 함께 쓴다."""

import json

from holdem.analysis.panel import PanelValues
from holdem.core.actions import ActionTaken, ActionType, Street
from holdem.session.records import PanelSnapshot


def action_from_row(row: tuple[int, int, str, int, int, int, int, int]) -> ActionTaken:
    seat, street, kind, paid, street_bet, is_all_in, pot_before, to_call_before = row
    return ActionTaken(
        seat=seat,
        street=Street(street),
        type=ActionType(kind),
        paid=paid,
        street_bet=street_bet,
        is_all_in=bool(is_all_in),
        pot_before=pot_before,
        to_call_before=to_call_before,
    )


def panel_from_row(
    row: tuple[int | None, int, float, float, float | None, str],
) -> PanelSnapshot | None:
    was_visible, opponents, random_equity, range_equity, required_equity, categories = row
    if was_visible is None:
        return None
    values = PanelValues(
        opponents, random_equity, range_equity, tuple(json.loads(categories)), required_equity
    )
    return PanelSnapshot(values, bool(was_visible))
