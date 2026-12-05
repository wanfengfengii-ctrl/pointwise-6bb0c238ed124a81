from app.seat_store import ReceiptRows, RoundReceipt


class ReadingReceipt(RoundReceipt):
    def matches_request(self, round_number, heard_symbols):
        return self.round_number == round_number and self.symbols == heard_symbols


class ReadingReceipts:
    def __init__(self, database):
        self.rows = ReceiptRows(database, ReadingReceipt)

    def find_request(self, show_id, request_id):
        return self.rows.find_request(show_id, request_id)

    def save_first(self, show, request_id, cue, heard_symbols):
        receipt = ReadingReceipt.from_round(show, request_id, cue, heard_symbols)
        self.rows.save(receipt)
        return receipt

    def get(self, receipt_id):
        return self.rows.get(receipt_id)


def export_reading_receipt(receipt):
    return receipt.export('reader')
