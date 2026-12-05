class EvidenceConflict(Exception):
    pass


def key_by_round(records, show_id, edition_id, fingerprint, round_count):
    if len(records) != round_count:
        raise EvidenceConflict('receipts do not cover the full edition')
    by_round = {}
    for record in records:
        if record.show_id != show_id:
            raise EvidenceConflict('receipt belongs to another show')
        if (record.edition_id, record.edition_fingerprint, record.round_count) != (
            edition_id, fingerprint, round_count,
        ):
            raise EvidenceConflict('receipts come from different edition snapshots')
        number = record.round_number
        if number < 1 or number > round_count or number in by_round:
            raise EvidenceConflict('receipt rounds are out of bounds or repeated')
        by_round[number] = record
    return by_round


def reconcile_rounds(show_id, emissions, readings):
    if not emissions or not readings:
        raise EvidenceConflict('receipts from both seats are required')
    origin = emissions[0]
    count = origin.round_count
    edition_id = origin.edition_id
    fingerprint = origin.edition_fingerprint
    emitted = key_by_round(emissions, show_id, edition_id, fingerprint, count)
    heard = key_by_round(readings, show_id, edition_id, fingerprint, count)
    rounds = []
    for number in range(1, count + 1):
        emission = emitted[number]
        reading = heard[number]
        if emission.cue_id != reading.cue_id or emission.symbols != reading.symbols:
            raise EvidenceConflict(f'emitted and heard facts disagree at round {number}')
        rounds.append({
            'round': number,
            'emission_ref': emission.receipt_id,
            'reading_ref': reading.receipt_id,
            'emission': emission.original,
            'reading': reading.original,
        })
    return edition_id, rounds
