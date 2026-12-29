"""The live view: its simulated camera, and what its small web server accepts."""

import json
import threading
import urllib.error
import urllib.request

import pytest

import live
from openrisc import Stuck


@pytest.fixture
def view(new):
    return live.Live(new)


@pytest.fixture
def address(view):
    server = live.serve(view, port=0)  # any free port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_port}'
    server.shutdown()
    server.server_close()


def ask(url, body=None, **headers):
    request = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(request, timeout=20) as answer:
        return answer.read()


def test_mode_goes_photo_video_playback_photo(view):
    names = [view.camera.name]
    for _ in range(3):
        view.step('mode')
        names.append(view.camera.name)
    assert names == ['photo', 'video', 'playback', 'photo']


def test_no_button_gets_stuck(view):
    for button in ('next', 'previous', 'menu', 'next', 'ok', 'next', 'ok', ''):
        assert view.step(button) == ''


def test_a_button_the_simulator_cannot_follow_resets_the_screen(view, monkeypatch):
    def fail(button):
        raise Stuck('needs the lens')

    monkeypatch.setattr(view.camera, 'press', fail)
    assert 'needs the real camera' in view.step('ok')
    assert (view.why, view.camera.name) == ('needs the lens', 'photo')


def test_page_and_screen_are_served(address):
    assert ask(address + '/') == live.PAGE.read_bytes()
    answer = json.loads(ask(address + '/screen', b'next', **{'X-Live': '1'}))
    assert answer['note'] == ''
    assert answer['image'].startswith('data:image/png;base64,')


@pytest.mark.parametrize(
    ('path', 'body', 'headers', 'status'),
    [
        ('/firmware', None, {}, 404),
        ('/screen', b'next', {}, 400),  # another web page cannot send the header
        ('/screen', b'format', {'X-Live': '1'}, 400),
        ('/other', b'next', {'X-Live': '1'}, 400),
    ],
)
def test_anything_else_is_refused(address, path, body, headers, status):
    with pytest.raises(urllib.error.HTTPError) as error:
        ask(address + path, body, **headers)
    assert error.value.code == status


def test_newest_saved_version_is_shown_by_default(written):
    assert live.newest().read_bytes() == written[-1]
