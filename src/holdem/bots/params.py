"""봇의 성향을 정하는 숫자."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BotParams:
    # 프리플랍 참가 범위: 상위 몇 %의 패까지 치는가. 0.2면 상위 20%
    enter_range: float
    """레이즈가 없을 때 들어가는 범위(콜 포함)."""
    raise_range: float
    """레이즈가 없을 때 레이즈하는 범위."""
    call_raise_range: float
    """레이즈를 받고도 남는 범위."""
    reraise_range: float
    """레이즈를 받고 다시 레이즈하는 범위."""

    aggression: float
    """0~1. 좋은 패로 체크/콜 대신 벳/레이즈하는 정도."""
    stickiness: float
    """콜 빈도. 필요 승률보다 이만큼 모자라도 콜한다. 음수면 여유가 있어야 콜한다."""
    bluff: float
    """0~1. 약한 패로 벳하는 정도."""
    mistake: float
    """승률을 잘못 읽는 크기(표준편차). 0.1이면 보통 10%p쯤 틀린다."""
    position_awareness: float
    """0~1. 자리에 따라 참가 범위와 블러핑을 바꾸는 정도."""
    tilt: float
    """0~1. 크게 잃은 뒤 흔들리는 정도. 0이면 틸트가 없다."""
    size_bias: float
    """벳 사이즈 취향. 0이면 고르게, 양수면 크게, 음수면 작게 치는 쪽으로 기운다."""
