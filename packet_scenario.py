import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import require_equal
from tests.support import RadioDay, book_request, show_action


CUES = [("N", [1, 2]), ("E", [2])]


def request_status(desk, path, body, expected, *, discard=False):
    actual, result = desk.request(path, body, discard=discard)
    require_equal(actual, expected, path)
    return result


def completion(reading):
    result = reading["completed"]
    if result is None:
        return None
    return result["cue_id"], result["packet_sequences"]


def run_fixed(day, edition):
    show_id = "fixed-comparison"
    day.load(show_id, edition)
    emissions, readings = day.perform(show_id, len(CUES))
    book = day.ok(day.logbook, "/books", book_request(show_id, emissions[::-1], readings[::-1]))
    observed = [(row["reading"]["cue_id"], row["emission"]["symbols"]) for row in book["rounds"]]
    require_equal(observed, CUES, "fixed program")
    return book


def run_interrupt(day, edition):
    show_id = "on-air-interrupt"
    load = {"show_id": show_id, "edition": edition, "interruptible": True}
    for desk, action in ((day.studio, "emit"), (day.reader, "hear")):
        day.ok(desk, "/shows", load)
        original = {"round": 1, "request_id": "ordinary"}
        if action == "hear":
            original["symbols"] = [1, 2]
        request_status(desk, show_action(show_id, action), original, 409)

    emit_path = show_action(show_id, "emit-packet")
    hear_path = show_action(show_id, "hear-packet")

    def emit(request_id, push="next"):
        return day.ok(day.studio, emit_path, {"request_id": request_id, "push": push})

    def hear(emission):
        packet = emission["packet"]
        reading = day.ok(day.reader, hear_path, {"packet": packet})
        require_equal(reading["packet"], packet, "actual received packet")
        return reading

    first = emit("first")
    urgent_request = {"request_id": "interrupt", "push": "urgent"}
    request_status(day.studio, emit_path, urgent_request, 200, discard=True)
    day.studio.restart()
    urgent = emit("interrupt", "urgent")
    require_equal(emit("interrupt", "urgent"), urgent, "urgent original receipt")
    request_status(day.studio, emit_path, {**urgent_request, "push": "next"}, 409)
    request_status(day.reader, hear_path, {"packet": urgent["packet"]}, 202)
    first_read = hear(first)
    require_equal(completion(first_read), None, "ordinary prefix")
    day.reader.restart()
    urgent_read = hear(urgent)
    require_equal(completion(urgent_read), ("E", [2]), "urgent completed first")
    require_equal(hear(first), first_read, "original prefix receipt")
    require_equal(hear(urgent), urgent_read, "original urgent reading")
    changed = {**urgent["packet"], "symbol": 9}
    request_status(day.reader, hear_path, {"packet": changed}, 409)

    emissions, readings = [first, urgent], [first_read, urgent_read]
    for number in (3, 4):
        emissions.append(emit(f"next-{number}"))
        readings.append(hear(emissions[-1]))
        if completion(readings[-1]) is not None:
            break

    if len(emissions) == 3:
        expected_sounds, ordinary_used, unused = [1, 2, 2], [1, 3], []
    else:
        expected_sounds, ordinary_used, unused = [1, 2, 1, 2], [3, 4], [1]
    packets = [receipt["packet"] for receipt in emissions]
    require_equal([p["sequence"] for p in packets], list(range(1, len(packets) + 1)), "packet order")
    require_equal([p["symbol"] for p in packets], expected_sounds, "actual sounds")
    completed = [completion(reading) for reading in readings if reading["completed"] is not None]
    require_equal(completed, [("E", [2]), ("N", ordinary_used)], "completed cues and evidence")
    request_status(day.studio, emit_path, {"request_id": "past-end", "push": "next"}, 409)

    missing = book_request(show_id, emissions[1:], readings[1:])
    request_status(day.logbook, "/books", missing, 409)
    body = book_request(show_id, emissions[::-1], readings[::-1])
    book = day.ok(day.logbook, "/books", body)
    require_equal([row["emission"] for row in book["packets"]], emissions, "physical emissions")
    require_equal([row["reading"] for row in book["packets"]], readings, "physical readings")
    require_equal([(row["cue_id"], row["packet_sequences"]) for row in book["completed"]], completed,
                  "sealed uses")
    require_equal(book["unused_sequences"], unused, "unused but emitted prefixes")
    return book


def main():
    parser = argparse.ArgumentParser(description="Exercise the radio program with N=[1,2] and E=[2]")
    parser.add_argument("--feature", action="store_true", help="exercise the opt-in packet workflow")
    args = parser.parse_args()
    with TemporaryDirectory() as folder, RadioDay(Path(folder)) as day:
        edition = day.prepare(CUES)
        day.workbench.stop()
        book = run_interrupt(day, edition) if args.feature else run_fixed(day, edition)
        day.studio.stop()
        day.reader.stop()
        day.logbook.restart()
        original = day.ok(day.logbook, "/books/" + book["book_id"])
        require_equal(original, book, "historical book with both seats stopped")
        print(json.dumps(original, ensure_ascii=False))


if __name__ == "__main__":
    main()
