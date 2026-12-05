from app.runtime import writing
from app.studio.load import StudioShows
from app.studio.receipts import EmissionReceipts


class EmissionConflict(Exception):
    pass


def emit_round(database, show_id, round_number, request_id):
    shows = StudioShows(database)
    receipts = EmissionReceipts(database)
    with writing(database):
        original = receipts.find_request(show_id, request_id)
        if original is not None:
            if not original.matches_request(round_number):
                raise EmissionConflict('request already succeeded with another round')
            return original
        show = shows.get(show_id)
        if show is None:
            return None
        cue = show.cue_to_emit(round_number)
        if cue is None:
            raise EmissionConflict('round is not the next emission on this show')
        shows.advance(show_id, round_number)
        return receipts.save_first(show, request_id, cue)
