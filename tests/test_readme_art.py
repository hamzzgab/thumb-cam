"""The README's banner, demo and filter chart are drawn from the newest build."""

from PIL import Image

import filters
import readme_art


def test_every_picture_is_drawn(new, tmp_path):
    readme_art.draw(new, tmp_path)
    sizes = {p.name: Image.open(p).size for p in tmp_path.iterdir()}
    assert set(sizes) == {'banner.png', 'demo.gif', 'filters.png'}
    assert sizes['banner.png'] == (1280, 400)
    assert Image.open(tmp_path / 'demo.gif').n_frames == len(readme_art.tour(new))


def test_the_chart_shows_the_cameras_filters_in_order():
    assert tuple(filters.NAMES) == readme_art.FILTERS
