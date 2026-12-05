from app.packets import interrupt_layout_problem
from app.runtime import writing
from app.seat_store import LoadedShow, ShowRows


class StudioLoadConflict(Exception):
    pass


class StudioShow(LoadedShow):
    def cue_to_emit(self, requested_round):
        if requested_round != self.next_round or requested_round > len(self.edition.cues):
            return None
        return self.edition.cues[requested_round - 1]


class StudioShows:
    def __init__(self, database):
        self.database = database
        self.rows = ShowRows(database, StudioShow)

    def load(self, show_id, edition, interruptible=False):
        with writing(self.database):
            problem = interrupt_layout_problem(edition) if interruptible else None
            if problem is not None:
                raise StudioLoadConflict(problem)
            show = self.rows.bind(show_id, edition, interruptible)
            if show.edition != edition or show.interruptible != interruptible:
                raise StudioLoadConflict('studio already loaded another edition for this show')
            return show

    def get(self, show_id):
        return self.rows.get(show_id)

    def advance(self, show_id, expected_round):
        if not self.rows.advance(show_id, expected_round):
            raise StudioLoadConflict('studio round changed before emission')
