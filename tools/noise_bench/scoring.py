"""Score transcriptions with the production record parser and word edits."""
import unicodedata
from server import config
from server.domain import parser


def _words(text):
    # Preserve Indic marks; only punctuation and case are normalized.
    return ''.join(' ' if unicodedata.category(c).startswith('P') else c
                   for c in unicodedata.normalize('NFC', text).casefold()).split()


def score(text, clip):
    lang = clip['lang'].split('-')[0]
    if lang == 'en':
        lang = 'hi'  # English is supported by each production pack.
    station = config.STATIONS[clip['station']]
    parsed = parser.parse(text, station, draft=clip.get('prior'), expect=clip.get('ask'), lang=lang)
    expected = clip['expected']
    if not expected:
        raise ValueError('at least one expected field is required')
    fields = {name: parsed['fields'].get(name) == value for name, value in expected.items()}
    ref, hyp = _words(clip['transcript']), _words(text)
    if not ref:
        raise ValueError('reference transcript must not be empty')
    previous = list(range(len(hyp) + 1))
    for i, word in enumerate(ref, 1):
        current = [i]
        for j, other in enumerate(hyp, 1):
            current.append(min(current[j-1] + 1, previous[j] + 1,
                               previous[j-1] + (word != other)))
        previous = current
    errors = previous[-1]
    return {'fields': fields, 'all_correct': all(fields.values()),
            'word_errors': errors, 'reference_words': len(ref), 'wer': errors / len(ref),
            'parsed_fields': parsed['fields']}
