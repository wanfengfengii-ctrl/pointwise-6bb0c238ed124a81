class EvidenceConflict(Exception):
    pass


def _unique(records, field):
    values = [getattr(record, field) for record in records]
    if len(set(values)) != len(values):
        raise EvidenceConflict(f'{field} values are repeated in the references')


def reconcile_packets(show_id, emissions, readings):
    if not emissions or not readings:
        raise EvidenceConflict('receipts from both seats are required')
    _unique(emissions, 'sequence')
    _unique(readings, 'sequence')
    _unique(emissions, 'receipt_id')
    _unique(readings, 'receipt_id')
    origin = emissions[0]
    edition_id = origin.edition_id
    fingerprint = origin.edition_fingerprint
    for record in (*emissions, *readings):
        if record.show_id != show_id:
            raise EvidenceConflict('receipt belongs to another show')
        if (record.edition_id, record.edition_fingerprint) != (edition_id, fingerprint):
            raise EvidenceConflict('receipts come from different edition snapshots')
    emitted = {record.sequence: record for record in emissions}
    heard = {record.sequence: record for record in readings}
    count = len(emitted)
    if count == 0 or set(emitted) != set(heard) or set(emitted) != set(range(1, count + 1)):
        raise EvidenceConflict('emitted and heard packets do not cover the same full run')
    for number in range(1, count + 1):
        if emitted[number].cue_id != heard[number].cue_id:
            raise EvidenceConflict(f'emitted and heard cues disagree at packet {number}')
        if emitted[number].symbol != heard[number].symbol:
            raise EvidenceConflict(f'emitted and heard sounds disagree at packet {number}')
    completions = [record for record in readings if record.completed is not None]
    seen_cues = set()
    used = set()
    packets = []
    for number in range(1, count + 1):
        packets.append({
            'sequence': number,
            'emission_ref': emitted[number].receipt_id,
            'reading_ref': heard[number].receipt_id,
            'emission': emitted[number].original,
            'reading': heard[number].original,
        })
    ordered = []
    for completion in completions:
        cue = completion.completed['cue_id']
        sequences = completion.completed['packet_sequences']
        if cue in seen_cues:
            raise EvidenceConflict(f'cue {cue} is completed twice')
        if any(not (1 <= value <= count) for value in sequences):
            raise EvidenceConflict(f'cue {cue} cites a packet outside the run')
        if any(value not in emitted for value in sequences):
            raise EvidenceConflict(f'cue {cue} cites an unemitted packet')
        if cue not in {emitted[value].cue_id for value in sequences}:
            raise EvidenceConflict(f'cue {cue} cites packets of another cue')
        seen_cues.add(cue)
        used.update(sequences)
        ordered.append({'cue_id': cue, 'packet_sequences': list(sequences)})
    if not ordered:
        raise EvidenceConflict('no cue was completed')
    urgent = [entry for entry in ordered if len(entry['packet_sequences']) == 1]
    ordinary = [entry for entry in ordered if len(entry['packet_sequences']) >= 2]
    if len(urgent) != 1 or len(ordinary) != 1 or len(ordered) != 2:
        raise EvidenceConflict('both the urgent and ordinary cues must complete exactly once')
    emitted_cues = {emitted[value].cue_id for value in emitted}
    if seen_cues != emitted_cues:
        raise EvidenceConflict('completed cues do not cover every emitted cue')
    unused = sorted(value for value in emitted if value not in used)
    # "completed" follows the actual finish order: the later maximum packet wins.
    completed = sorted(ordered, key=lambda entry: max(entry['packet_sequences']))
    return edition_id, packets, completed, unused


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
