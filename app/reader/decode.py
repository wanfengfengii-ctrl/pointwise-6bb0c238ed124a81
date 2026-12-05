from app.assets.symbols import parse_symbols
from app.reader.load import ReaderShows
from app.reader.receipts import ReadingReceipts
from app.runtime import writing


class ReadingConflict(Exception):
    pass


def decode_current_cue(show, round_number, heard_symbols):
    cue = show.expected_cue()
    if cue is None or round_number != show.next_round:
        raise ReadingConflict('round is not the next reading on this show')
    if cue.symbols != heard_symbols:
        raise ReadingConflict('heard symbols do not match the sound for this round')
    return cue


def hear_round(database, show_id, round_number, request_id, symbols):
    heard_symbols = parse_symbols(symbols)
    shows = ReaderShows(database)
    receipts = ReadingReceipts(database)
    with writing(database):
        original = receipts.find_request(show_id, request_id)
        if original is not None:
            if not original.matches_request(round_number, heard_symbols):
                raise ReadingConflict('request already succeeded with different parameters')
            return original
        show = shows.get(show_id)
        if show is None:
            return None
        cue = decode_current_cue(show, round_number, heard_symbols)
        shows.advance(show_id, round_number)
        return receipts.save_first(show, request_id, cue, heard_symbols)
