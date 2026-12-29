"""The file on the card must not need replacing when only the firmware's look changes."""

import hashlib

import fun_app

ON_THE_CARD = '7571dec391195adc4c439367189686b00cea56c601ce060dec0acdf99337426e'


def test_the_card_file_is_the_one_made_for_version_10():
    """If Fun itself is changed on purpose, put the new file on the card and its checksum here."""
    assert hashlib.sha256(fun_app.make()[0]).hexdigest() == ON_THE_CARD
