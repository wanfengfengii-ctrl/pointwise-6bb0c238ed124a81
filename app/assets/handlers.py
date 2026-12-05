from app.assets.catalog import SoundCatalog


def handle_sound_request(database, body):
    version = SoundCatalog(database).put_sound(body.get('name'), body.get('symbols'))
    return version.export()
