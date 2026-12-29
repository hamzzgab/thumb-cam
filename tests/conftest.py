"""What several tests share: the original firmware, the newest build and every version so far."""

import os
import random

import pytest

import build
import firmware
import smooth_letters


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup():
    return (yield from skip_without_firmware())


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call():
    return (yield from skip_without_firmware())


def skip_without_firmware():
    """A public copy has no firmware, so tests that need it are skipped there, and counted as skipped."""
    try:
        return (yield)
    except firmware.NoBackup:
        pytest.skip('needs a backup of the camera')


def pytest_collection_modifyitems(config, items):
    """check.py runs the tests as several processes. TEST_PART=2/6 keeps the third of every six tests."""
    part = os.environ.get('TEST_PART')
    if not part:
        return
    mine, parts = map(int, part.split('/'))
    config.hook.pytest_deselected(items=[t for i, t in enumerate(items) if i % parts != mine])
    items[:] = items[mine::parts]


@pytest.fixture(autouse=True)
def same_random_numbers_every_time():
    random.seed(20261229)


@pytest.fixture(scope='session')
def built():
    return build.build()


@pytest.fixture(scope='session')
def stock(built):
    return built[0]


@pytest.fixture(scope='session')
def new(built):
    return built[1]


@pytest.fixture(scope='session')
def old_look(stock):
    """The build just before the new lists and labels, which draw everything in their own way."""
    return build.changed(stock, build.CHANGES[: build.CHANGES.index(smooth_letters)])


@pytest.fixture(scope='session')
def written():
    """The numbered versions only, not what this computer happens to have written besides."""
    return [firmware.version(number) for number in firmware.VERSION_SHAS]


@pytest.fixture(scope='session')
def version8():
    """The last version with the old look."""
    return firmware.version(8)


@pytest.fixture(scope='session')
def before(written, new):
    """The newest version that differs from the build."""
    return next(v for v in reversed(written) if v != new)
