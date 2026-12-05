from contextlib import closing
from http.client import HTTPConnection, HTTPException
import json
from urllib.parse import quote, urlsplit


def seat_port(url):
    address = urlsplit(url)
    if (address.scheme != 'http' or address.hostname != '127.0.0.1'
            or address.username is not None or address.password is not None
            or address.path not in ('', '/') or address.query or address.fragment
            or address.port is None or address.port == 0):
        raise ValueError('seat source must be a loopback HTTP origin with an explicit port')
    return address.port


class SourceUnavailable(Exception):
    pass


class SeatReceiptSource:
    def __init__(self, studio_url, reader_url):
        self.studio_port = seat_port(studio_url)
        self.reader_port = seat_port(reader_url)

    def fetch_emission(self, receipt_id):
        return self.fetch(self.studio_port, receipt_id)

    def fetch_reading(self, receipt_id):
        return self.fetch(self.reader_port, receipt_id)

    @staticmethod
    def fetch(port, receipt_id):
        path = '/receipts/' + quote(receipt_id, safe='')
        try:
            with closing(HTTPConnection('127.0.0.1', port, timeout=3)) as connection:
                connection.request('GET', path)
                with connection.getresponse() as response:
                    if response.status == 404:
                        return None
                    if response.status != 200:
                        raise SourceUnavailable('seat could not supply its receipt')
                    return json.loads(response.read().decode('utf-8'))
        except (OSError, HTTPException, ValueError, RecursionError) as error:
            raise SourceUnavailable('seat receipt could not be read') from error
