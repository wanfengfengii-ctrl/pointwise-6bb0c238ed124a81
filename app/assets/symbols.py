import hashlib
import json

from app.fields import InputError


def parse_symbols(value):
    if not isinstance(value, list) or not value:
        raise InputError('symbols must be a nonempty array of integers')
    if any(type(symbol) is not int for symbol in value):
        raise InputError('every symbol must be an integer')
    return tuple(value)


def symbol_digest(symbols):
    encoded = json.dumps(symbols, separators=(',', ':')).encode('ascii')
    return hashlib.sha256(encoded).hexdigest()
