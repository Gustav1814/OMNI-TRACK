"""Memory guard: throttle processing FPS only under real pressure, and always recover."""
import pytest

from app.services.pipeline import memory_fps_scale

LIMIT, MIN_FREE = 90.0, 1.2


def test_throttles_when_over_limit_and_little_free():
    assert memory_fps_scale(96, 0.6, 1.0, LIMIT, MIN_FREE) == 0.7


def test_floor_is_0_2x():
    s = 1.0
    for _ in range(20):
        s = memory_fps_scale(97, 0.4, s, LIMIT, MIN_FREE)
    assert s == 0.2


def test_no_throttle_when_percent_high_but_gigabytes_free():
    # A busy 16 GB desktop: 91 % used but 1.5 GB free is not pressure.
    assert memory_fps_scale(91, 1.5, 1.0, LIMIT, MIN_FREE) == 1.0


def test_recovers_with_two_gb_free_even_above_80_percent():
    # The case that used to stick at 1.2 FPS: 87 % used, 2 GB free, scale 0.2.
    s = 0.2
    for _ in range(10):
        s = memory_fps_scale(87, 2.0, s, LIMIT, MIN_FREE)
    assert s == pytest.approx(1.0)


def test_recovers_when_percent_drops():
    assert memory_fps_scale(84, 1.0, 0.49, LIMIT, MIN_FREE) == pytest.approx(0.7)


def test_holds_between_thresholds():
    # 88 % with 1.5 GB free: neither pressure nor clear relief, keep the current scale.
    assert memory_fps_scale(88, 1.5, 0.49, LIMIT, MIN_FREE) == 0.49
