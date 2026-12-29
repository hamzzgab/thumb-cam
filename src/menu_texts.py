"""The words of the new menus, in English. In any other language the camera's own words are drawn."""

TEXTS = {  # the camera's word number: (name, help line)
    0x46: ('Language', 'Words on the menus'),
    0x7E: ('Photo Size', 'How big saved photos are'),
    0x69: ('Date on Photos', 'Print the date on photos'),
    0x4E: ('Auto Off', 'When no button is pressed'),
    0x4F: ('Screen Off', 'Saves the battery'),
    0x4A: ('Volume', 'Buttons and shutter'),
    0x49: ('Date and Time', 'Set the clock'),
    0x4D: ('Format Card', 'Erases everything on it'),
    0x52: ('Reset', 'Back to default settings'),
    0x53: ('Version', 'Thumb camera'),
    0x00: ('English', ''),
    0x14: ('Off', ''),
    0x15: ('On', ''),
    0x16: ('OK', ''),
    0x17: ('Cancel', ''),
    **{0x1F + n: (str(n), '') for n in range(9)},
    0x34: ('1 min', ''),
    0x35: ('2 min', ''),
    0x36: ('3 min', ''),
    0x37: ('5 min', ''),
    **{0x95 + n: (f'{m}M', '') for n, m in {0: 40, 2: 20, 5: 12, 6: 10, 7: 8, 8: 5, 9: 3, 11: 1}.items()},
}
MESSAGES = {  # the same for words outside the lists: messages, and the delete menu
    0x59: ('No card', ''),
    0x5A: ('Card is full', ''),
    0x5B: ('No files', ''),
    0x5C: ('No power', ''),
    0x5D: ('Please wait', ''),
    0x5E: ('Card formatted', ''),
    0x5F: ('Format failed', ''),
    0x60: ('Cannot be undone', ''),  # under the delete menu
    0x6F: ('Delete all', ''),
    0x74: ('File is locked', ''),
    0x76: ('Delete this', ''),
    0xA2: ('Format the card', ''),
    0xA8: ('Low battery', ''),
    0xBC: ('Done', ''),
    0xBD: ('Failed', ''),
    0xD0: ('Memory is full', ''),
    0xD7: ('Fully charged', ''),
}
LANGUAGES = {  # the names in the language list that this font has letters for
    0x04: 'Deutsch',
    0x05: 'Français',
    0x06: 'русский',
    0x07: 'Italia',
    0x0B: 'Nederlands',
    0x0C: 'український',
    0x0D: 'español',
    0x0E: 'português',
    0x0F: 'Polski',
    0x10: 'čeština',
    0x11: 'Türkiye',
    0xE0: 'Magyar',
    0xE1: 'Dansk',
}
EXTRA = 'çêñüčšрускийаїнь'  # letters outside ASCII. Each is kept as a sign that no name uses:
SIGNS = '!"#$%&\'*+,/;<=>?'
FROM_THE_CAMERA = 'E08-5295G 260713 V1.1 memory malloc failed'  # text it shows that isn't in a word list
SCREEN_LIGHT, FULL = 0xC7, 0x2D
LIGHT_TEXTS = {  # screen_light.py's own words, stored after everything else
    SCREEN_LIGHT: ('Screen Light', 'Dimmer for the night'),
    **{FULL + n: (name, '') for n, name in enumerate(('Full', 'Medium', 'Dim', 'Night'))},
}
DATE_ON_PHOTOS = 0x69
ALL = TEXTS | MESSAGES | {word: (name, '') for word, name in LANGUAGES.items()}
WORDS = max(ALL) + 1
LONGEST = 45  # most bytes a name and its help line take together, each with an end mark


def code(ch):
    """The character a big letter is stored as."""
    return SIGNS[EXTRA.index(ch)] if ch in EXTRA else ch


def stored(word):
    """A name and its help line, as the camera keeps them."""
    data = b''.join(''.join(map(code, text)).encode('ascii') + b'\0' for text in ALL[word])
    assert len(data) <= LONGEST, f'{ALL[word][0]} is too long'
    return data


def characters():
    """Which characters each kind of letter needs: for names, for values and labels, and for the help line."""
    names = ''.join(name for name, _ in TEXTS.values())
    values = ''.join(name for name, note in TEXTS.values() if not note)
    notes = ''.join(note for _, note in TEXTS.values())
    return {
        'big': set(names),
        'small': set(values + '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ./:-%'),
        'help': set(names + notes + '0123456789/'),
    }


def more_characters():
    """What the messages, the date setting, the language list, the self-timer and the battery need besides."""
    names = ''.join(name for name, _ in ALL.values())
    titles = ''.join(name for name, _ in MESSAGES.values())
    have = characters()
    return {
        'big': set(names + FROM_THE_CAMERA + '0123456789:') - have['big'],
        'help': set(titles) - have['help'],
        'timer': set('0123456789'),
        'battery': set('0123456789%'),
    }


def light_characters():
    """What the screen light's words need besides."""
    levels = ''.join(name for name, note in LIGHT_TEXTS.values() if not note)
    return {'small': set(levels) - characters()['small']}
