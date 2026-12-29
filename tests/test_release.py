"""The name of a pull request decides the version, and a public copy holds nothing private."""

import re

import pytest

import release


@pytest.fixture
def pieces(stock):
    return release.firmware_pieces()


def test_nothing_shared_is_private(pieces):
    names = release.shared_files()
    assert 'README.md' in names and not any(n.startswith('firmware/') for n in names)
    for name in names:
        assert list(release.problems(name, (release.ROOT / name).read_bytes(), pieces)) == [], name


def test_firmware_is_found_however_it_is_stored(pieces, stock):
    part = stock[0x20001:0x20101]
    assert [*release.problems('a.txt', b'x' + part, pieces)] == ["holds a piece of the maker's firmware"]
    assert [*release.problems('a.py', part.hex().encode(), pieces)] == [
        "holds a piece of the maker's firmware"
    ]


@pytest.mark.parametrize('text', [b'/Users' + b'/someone/x', b'someone' + b'@gmail.com'])
def test_personal_details_are_found(text):
    assert [*release.problems('a.md', text, set())] == ['holds a personal address or folder']


def test_unknown_files_are_refused():
    assert [*release.problems('a.bin', b'', set())] == ['unexpected kind of file']


def test_a_public_copy(pieces, tmp_path):
    names = release.make_public(tmp_path / 'copy')
    copied = {str(p.relative_to(tmp_path / 'copy')) for p in (tmp_path / 'copy').rglob('*') if p.is_file()}
    assert copied == set(names)
    assert re.search(r'^firmware/$', (tmp_path / 'copy/.gitignore').read_text(), re.M)
    with pytest.raises(ValueError, match='new folder'):
        release.make_public(tmp_path / 'copy')


@pytest.mark.parametrize(
    ('title', 'body', 'tag'),
    [
        ('fix: date in the wrong colour', '', 'v9.2.4'),
        ('perf(lists): scroll faster', '', 'v9.2.4'),
        ('feat: import from two cards', '', 'v9.3.0'),
        ('feat!: add Screen Light', '', 'v10.0.0'),
        ('fix(menu)!: other order', '', 'v10.0.0'),
        ('feat: new settings', 'Words.\n\nBREAKING CHANGE: needs a camera update', 'v10.0.0'),
        ('docs: explain undo', '', None),
        ('chore(deps): bump pytest', '', None),
    ],
)
def test_the_name_of_a_pull_request_decides_the_version(title, body, tag):
    assert release.next_tag(title, body, ['original', 'v1', 'v8.9.9', 'v9', 'v9.2.3', 'v9.1.8']) == tag


def test_the_old_short_tags_count():
    assert release.next_tag('feat!: more', '', ['v8', 'v9']) == 'v10.0.0'
    assert release.next_tag('fix: first', '', []) == 'v0.0.1'


@pytest.mark.parametrize('title', ['Add a timer', 'feature: timer', 'feat:', 'feat timer', 'Feat: timer', ''])
def test_other_names_are_refused(title):
    with pytest.raises(ValueError, match='Start the name with'):
        release.next_tag(title, '', ['v9'])


def test_the_command(capsys):
    for args in ([], ['next'], ['publish', 'x'], ['public', 'x', 'y'], ['next', 'Oops']):
        with pytest.raises(SystemExit):
            release.main(args)
    release.main(['next', 'docs: tidy'])
    release.main(['next', 'feat: x', 'Text'])
    assert re.fullmatch(r'\nv\d+\.\d+\.0\n', capsys.readouterr().out)
