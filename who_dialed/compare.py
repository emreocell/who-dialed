def compare(old, new):
    before, after = old["sites"], new["sites"]
    return {
        "new": {s: sorted(after[s]) for s in sorted(after.keys() - before.keys())},
        "gone": {s: sorted(before[s]) for s in sorted(before.keys() - after.keys())},
        "same": {s: sorted(before[s].keys() | after[s].keys()) for s in sorted(before.keys() & after.keys())},
    }
