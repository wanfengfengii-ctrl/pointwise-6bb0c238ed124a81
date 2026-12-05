class InputError(ValueError):
    """A malformed public input field."""


def require_object(value, field):
    if not isinstance(value, dict):
        raise InputError(f'{field} must be an object')
    return value


def require_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise InputError(f'{field} must be nonempty text')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as error:
        raise InputError(f'{field} must contain valid Unicode text') from error
    return value


def require_integer(value, field):
    if type(value) is not int:
        raise InputError(f'{field} must be an integer')
    return value
