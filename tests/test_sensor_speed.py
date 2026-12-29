"""Check the lens chip's speed settings: right values, nothing else touched."""

import pytest

import sensor_speed

STEPS, LINES = (1, 0x02), (1, 0xF7)
LIMITS = (((2, 0xBE), (2, 0xBF)), ((2, 0xD0), (2, 0xD1)))  # the same limit twice: low byte, high byte


def differences(stock, new):
    pairs = zip(sensor_speed.settings(stock), sensor_speed.settings(new), strict=True)
    return {(page, reg): (a, b) for (_, page, reg, a), (*_, b) in pairs if a != b}


def test_same_settings_in_the_same_order(stock, new):
    a, b = sensor_speed.settings(stock), sensor_speed.settings(new)
    assert [row[:3] for row in a] == [row[:3] for row in b]


def test_only_the_exposure_limit_and_start_value_change(stock, new):
    planned = {k: v for k, v in sensor_speed.CHANGES.items() if v[0] != v[1]}
    assert differences(stock, new) == planned


@pytest.mark.parametrize(('image', 'speed'), [('stock', 12.5), ('new', 25)])
def test_all_limits_agree_with_each_other(request, image, speed):
    settings = sensor_speed.settings(request.getfixturevalue(image))
    values = {(page, reg): v for _, page, reg, v in reversed(settings)}  # the first of each counts
    for low, high in LIMITS:
        assert values[low] | values[high] << 8 == values[STEPS] * values[LINES]
    assert 100 / values[STEPS] == speed


def test_no_other_bytes_change_in_the_block(stock, new):
    changed = [i for i in range(0x8B000, 0x8C000) if stock[i] != new[i]]
    assert len(changed) == len(differences(stock, new))
