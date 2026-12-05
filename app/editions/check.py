from collections import Counter
from uuid import uuid4

from app.assets.versions import VersionStore
from app.editions.drafts import PreviewRecord, PreviewStore
from app.editions.payload import FixedCue
from app.runtime import writing


class UnknownSoundVersion(LookupError):
    pass


def find_duplicate_cues(cues):
    counts = Counter(cue.symbols for cue in cues)
    return tuple(cue.cue_id for cue in cues if counts[cue.symbols] > 1)


def preview_edition(database, draft):
    versions = VersionStore(database)
    previews = PreviewStore(database)
    with writing(database):
        resolved = []
        for round_number, line in enumerate(draft, 1):
            version = versions.get(line.version_id)
            if version is None:
                raise UnknownSoundVersion(line.version_id)
            resolved.append(FixedCue(round_number, line.cue_id, version.version_id, version.symbols))
        cues = tuple(resolved)
        preview = PreviewRecord(uuid4().hex, cues, find_duplicate_cues(cues))
        previews.save(preview)
        return preview
