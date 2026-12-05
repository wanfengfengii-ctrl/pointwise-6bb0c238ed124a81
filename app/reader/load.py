from app.packets import interrupt_layout_problem
from app.runtime import writing
from app.seat_store import LoadedShow, ShowRows


class ReaderLoadConflict(Exception):
    pass


class ReaderShow(LoadedShow):
    def expected_cue(self):
        if self.next_round > len(self.edition.cues):
            return None
        return self.edition.cues[self.next_round - 1]


class ReaderShows:
    def __init__(self, database):
        self.database = database
        self.rows = ShowRows(database, ReaderShow)

    def load(self, show_id, edition, interruptible=False):
        with writing(self.database):
            problem = interrupt_layout_problem(edition) if interruptible else None
            if problem is not None:
                raise ReaderLoadConflict(problem)
            show = self.rows.bind(show_id, edition, interruptible)
            if show.edition != edition or show.interruptible != interruptible:
                raise ReaderLoadConflict('reader already loaded another edition for this show')
            return show

    def get(self, show_id):
        return self.rows.get(show_id)

    def advance(self, show_id, expected_round):
        if not self.rows.advance(show_id, expected_round):
            raise ReaderLoadConflict('reader round changed before recording the reading')
