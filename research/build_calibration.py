"""Rebuild the public calibration summary with Python 3.9+ and no network access.

--check compares the checked-in asset to the aggregate CSV. --verify-nights FILE
also reconstructs the threshold and monthly groups from independently licensed
per-night returns. Input fields: date (entry session), group (ordinary/event),
events (pipe-delimited earnings, cpi, employment), return (signed decimal, so
0.025 is +2.5%). One scored SNDK session per row for the published window.
Additional input fields are ignored. Individual observations are never published.
"""
import argparse
import csv
import json
import math
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "research" / "calibration-sample.csv"
ASSET = ROOT / "assets" / "research-data.js"
CLASSES = ("down", "flat", "up")
EVENTS = ("earnings", "cpi", "employment")
GROUPS = ("event", "ordinary")
MONTHS = tuple(f"2026-{month:02}" for month in range(6, 12))
START, END = "2026-06-01", "2026-11-30"
# Type-7 75th percentile of the original absolute simple returns. The aggregate
# CSV contains only class counts, so this measured constant is published separately.
THRESHOLD = 0.06633826668373277
PSEUDO_NIGHTS = 10


def read_counts():
    values = {}
    with TABLE.open(encoding="utf8", newline="") as infile:
        reader = csv.DictReader(infile)
        if reader.fieldnames != ["month", "group", *CLASSES, *EVENTS]:
            raise ValueError("Unexpected aggregate CSV fields")
        for row in reader:
            key = row["month"], row["group"]
            counts = Counter({name: int(row[name]) for name in CLASSES + EVENTS})
            if key in values or min(counts.values()) < 0:
                raise ValueError(f"Invalid or repeated aggregate row {key}")
            nights = sum(counts[name] for name in CLASSES)
            labels = sum(counts[name] for name in EVENTS)
            if ((key[1] == "ordinary" and labels) or
                    (key[1] == "event" and (labels < nights or any(counts[e] > nights for e in EVENTS)))):
                raise ValueError(f"Inconsistent event coverage for {key}")
            values[key] = counts
    if set(values) != {(m, g) for m in MONTHS for g in GROUPS}:
        raise ValueError("Every month requires an event and an ordinary group")
    return values


def verify_nights(filename, public_counts):
    """Verify the private percentile and reproduce every public cell without exporting inputs."""
    rows = {}
    with filename.open(encoding="utf8", newline="") as infile:
        reader = csv.DictReader(infile)
        if not {"date", "group", "events", "return"} <= set(reader.fieldnames or []):
            raise ValueError("Expected date, group, events, return (decimal units)")
        for item in reader:
            day = date.fromisoformat(item["date"]).isoformat()
            kinds = item["events"].split("|") if item["events"] else []
            group = "event" if kinds else "ordinary"
            change = float(item["return"])
            if (day in rows or not START <= day <= END or
                    group != item["group"] or set(kinds) - set(EVENTS) or
                    len(kinds) != len(set(kinds)) or not math.isfinite(change) or change < -1):
                raise ValueError(f"Invalid input for session {day}")
            rows[day] = group, kinds, change
    if len(rows) != sum(sum(c[k] for k in CLASSES) for c in public_counts.values()):
        raise ValueError("Observation count differs from the public sample")
    magnitudes = sorted(abs(change) for _, _, change in rows.values())
    rank = 0.75 * (len(magnitudes) - 1)
    lower, upper = math.floor(rank), math.ceil(rank)
    threshold = magnitudes[lower] + (rank-lower) * (magnitudes[upper]-magnitudes[lower])
    if not math.isclose(threshold, THRESHOLD, rel_tol=1e-12, abs_tol=1e-15):
        raise ValueError("Recalculated threshold differs from the frozen measurement")
    rebuilt = {key:Counter() for key in public_counts}
    for day, (group, kinds, change) in rows.items():
        label = "down" if change <= -threshold else "up" if change >= threshold else "flat"
        cell = rebuilt[day[:7], group]
        cell[label] += 1
        cell.update(kinds)
    if any(rebuilt[key][k] != public_counts[key][k] for key in rebuilt for k in CLASSES + EVENTS):
        raise ValueError("Recalculated classes or event memberships differ from the public sample")


def n_nights(counts):
    return sum(counts[k] for k in CLASSES)


def class_counts(counts):
    return {k:counts[k] for k in CLASSES}


def build(data):
    group_counts = {g:sum((data[m, g] for m in MONTHS), Counter()) for g in GROUPS}
    all_counts = group_counts["ordinary"] + group_counts["event"]
    total = n_nights(all_counts)
    if total <= 0:
        raise ValueError("Empty calibration")
    prior = {k:all_counts[k] / total for k in CLASSES}
    groups = []
    for name, counts in (("all", all_counts), *group_counts.items()):
        size = n_nights(counts)
        prob = prior if name == "all" else {
            k:(counts[k] + PSEUDO_NIGHTS * prior[k]) / (size + PSEUDO_NIGHTS) for k in CLASSES
        }
        groups.append({"id":name, "nights":size, **class_counts(counts),
                       "probPct":{k:100*prob[k] for k in CLASSES}})
    months = []
    for month in MONTHS:
        count = data[month,"event"] + data[month,"ordinary"]
        months.append({"month":month, "nights":n_nights(count), **class_counts(count),
                       "eventNights":n_nights(data[month,"event"]),
                       "ordinaryNights":n_nights(data[month,"ordinary"])})
    archived = json.loads((TABLE.parent / "retired-direction.json").read_text(encoding="utf8"))
    scored = archived["scored"]
    methods = []
    for key, source_key, label in (("claude", "model", "Claude"),
                                   ("momentum", "momentum", "Late-day momentum"),
                                   ("alwaysUp", "always_up", "Always up")):
        hits = archived["correct"][source_key]
        methods.append({"id":key, "label":label, "hits":hits, "scored":scored, "hitPct":100*hits/scored})
    first_entry, last_entry = archived["entry_date_range"]
    return {
        "calibration":{
            "start":START, "end":END, "lastExit":"2026-12-01", "nights":total,
            "thresholdPct":100 * THRESHOLD, "groups":groups, "months":months,
            "eventCounts":{k:all_counts[k] for k in EVENTS}, "pseudoNights":PSEUDO_NIGHTS,
            "units":"thresholdPct and probPct are percentages. Class and event fields are counts.",
            "sources":[
                {"label":"Historical stock-minute archive","url":"https://huggingface.co/datasets/syncster-data/historical-market-data"},
                {"label":"Sandisk split disclosure","url":"https://www.sandisk.com/company/newsroom/press-releases/2026/2026-10-29-sandisk-reports-fiscal-first-quarter-2027-financial-results"},
                {"label":"Federal release schedules","url":"https://www.whitehouse.gov/omb/information-resources/guidance/us-principal-federal-economic-indicators/"},
                {"label":"BLS release calendar","url":"https://www.bls.gov/schedule/2026/"},
                {"label":"Sandisk August advance announcement","url":"https://www.sandisk.com/company/newsroom/press-releases/2026/2026-07-09-sandisk-report-fiscal-fourth-quarter-fiscal-year-2026-results-august-5"},
                {"label":"Sandisk October advance announcement","url":"https://www.sandisk.com/company/newsroom/press-releases/2026/2026-09-29-sandisk-to-report-first-quarter-fiscal-year-2027-results-on-october-29-2026"},
            ]},
        "legacy":{
            "label":"Archived direction replay", "start":first_entry, "end":last_entry,
            "scheduledNights":archived["sessions"], "archivedAsOf":archived["archived_as_of"],
            "scoredNights":scored, "simulatedOptionEntries":archived["model_option_entries"], "methods":methods,
            "source":f"Entry window ended {last_entry}. Archived at {archived['archived_as_of']}.",
            "limitations":[
                "The final overnight outcome was pending when this earlier report was archived.",
                "A later model replayed historical inputs without live news. Model memory can affect historical results.",
                "Direction was evaluated using the next session’s 09:45 minute open. The new protocol uses the preceding completed minute close.",
                "The model selected zero simulated option entries in this replay. Directional hits do not measure options profit.",
            ]},
        "forward":{
            "start":"2026-12-01", "plannedNights":120, "completedNights":0, "scoredNights":0,
            "asOf":"2026-12-01", "status":"launch", "netReturnPct":None, "maxDrawdownPct":None,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the checked-in JavaScript without writing")
    parser.add_argument("--verify-nights", type=Path, metavar="FILE", help="verify the study with your licensed observations (read only)")
    args = parser.parse_args()
    counts = read_counts()
    if args.verify_nights:
        verify_nights(args.verify_nights, counts)
    payload = json.dumps(build(counts), indent=2, ensure_ascii=False, allow_nan=False)
    text = "// Generated by research/build_calibration.py from published aggregate counts and the frozen protocol.\nwindow.SNDK_RESEARCH = " + payload + ";\n"
    if args.check or args.verify_nights:
        if not ASSET.is_file() or ASSET.read_text(encoding="utf8") != text:
            parser.exit(1, "Research asset differs. Run python3 research/build_calibration.py to regenerate it.\n")
        print("Verified the public aggregate summary." if not args.verify_nights else
              "Verified the threshold, monthly counts, event tags, and public summary.")
    else:
        ASSET.parent.mkdir(exist_ok=True)
        ASSET.write_text(text, encoding="utf8")
        print("Updated assets/research-data.js.")


if __name__ == "__main__":
    main()
