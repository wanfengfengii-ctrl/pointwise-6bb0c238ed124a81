from app.editions.check import UnknownSoundVersion, preview_edition
from app.editions.drafts import parse_draft
from app.editions.payload import export_fixed_edition
from app.editions.releases import ReleaseConflict, ReleaseStore
from app.fields import require_text
from app.runtime import HTTPProblem


def handle_edition_request(database, collection, body):
    if collection == 'previews':
        draft = parse_draft(body.get('cues'))
        try:
            return preview_edition(database, draft).export()
        except UnknownSoundVersion as error:
            raise HTTPProblem(404, 'unknown sound version') from error
    if collection == 'editions':
        preview_id = require_text(body.get('preview_id'), 'preview_id')
        try:
            edition = ReleaseStore(database).issue(preview_id)
        except ReleaseConflict as error:
            raise HTTPProblem(409, str(error)) from error
        if edition is None:
            raise HTTPProblem(404, 'unknown preview')
        return {'edition_id': edition.edition_id, 'edition': export_fixed_edition(edition)}
    raise HTTPProblem(404, 'unknown endpoint')
