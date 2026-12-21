"""Gate weekly publication using the three generated JSON documents only.

Usage: python tools/check_outputs.py prev_clock.json output/clock.json
The previous file may be absent or may belong to the old model.
"""
import json
import math
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

CELLS = {f"{i}{g}" for i in range(3) for g in range(3)}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def month(text):
    d = date.fromisoformat(text + "-01")
    return d.year * 12 + d.month


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def percentile(value):
    check(number(value) and 0 <= value <= 100, f"invalid percentile or share {value}")
    return min(2, int(value * 3 / 100))


def validate_feeds(clock, feeds, inputs):
    checked = date.fromisoformat(feeds["checked"])
    built = date.fromisoformat(clock["generated"])
    today = datetime.now(timezone.utc).date()
    check(0 <= (built - checked).days <= 1 and built <= today, "mismatched collection and build dates")
    now = month(str(today)[:7])
    check(1 <= now - month(clock["latest_month"]) <= 3, "stale or unfinished reading")
    check(1 <= now - month(clock["returns_through"]) <= 4, "stale or unfinished stock history")
    sources = feeds["series"]
    check(set(sources) == set(inputs) | {"USREC", "FRENCH"}, "feed list differs from clock inputs")
    check(sum(s["status"] == "cached" for s in sources.values()) <= 5, "too many cached sources")
    for sid, feed in sources.items():
        check(feed["status"] in ("ok", "cached") and feed["stale"] is False, f"{sid} stale or missing")
        release = date.fromisoformat(feed["latest"])
        fetched = date.fromisoformat(feed["fetched"]) if feed["fetched"] else None
        check(release <= (fetched or checked) <= checked, f"{sid} inconsistent source dates")
        if feed["status"] == "ok":
            check(fetched == checked, f"{sid} marked fresh without verification")
        if sid == "ICSA":
            # Monthly averages use only months containing all Saturday releases.
            check(release.weekday() == 5, "claims date is not a Saturday")
            if (release + timedelta(days=7)).month == release.month:
                release = release.replace(day=1) - timedelta(days=1)
        if sid in inputs:
            check(str(release)[:7] == inputs[sid]["asof"], f"{sid} observation date mismatch")
    check(sources["FRENCH"]["latest"][:7] == clock["returns_through"], "market date mismatch")


def validate_history(clock, audit, inputs):
    series = clock["series"]
    check(set(clock["zones"]) == CELLS, "expected nine zones")
    check(series[-1] == clock["current"] and series[-1]["m"] == clock["latest_month"],
          "latest reading differs from series")
    check(all(audit[k] == clock[k] for k in ("model", "latest_month")), "audit and clock differ")
    switches = audit["switches"]
    check(set(switches) == {p["m"] for p in series}, "missing or extra audit months")
    for index, p in enumerate(series):
        m = p["m"]
        check(month(m) == month("1973-01") + index, f"missing or duplicate month near {m}")
        check(p["z"] == f'{percentile(p["y"])}{percentile(p["x"])}', f"wrong zone at {m}")
        check(p["rec"] in (0, 1, None), f"invalid recession flag at {m}")
        ranks = p["r"]
        check(len(p["v"]) == len(ranks) == len(inputs), f"input vector width at {m}")
        check(ranks[:9].count(None) <= 3 and ranks[9:].count(None) <= 2, f"thin reading at {m}")
        for info, value, rank in zip(inputs.values(), p["v"], ranks):
            if rank is None:
                check(value is None, f"unranked observation at {m}")
            else:
                percentile(rank)
                check(number(value) and month(m) - info["delay"] <= month(info["asof"]),
                      f"invalid or unreleased {info['id']} value at {m}")
        seen = set()
        for sid, alternative in switches[m]:
            check(sid in inputs and sid not in seen, f"unknown or repeated switch at {m}")
            seen.add(sid)
            j = list(inputs).index(sid)
            window = series[max(0, index - 2):index + 1]
            check(any(row["r"][j] is not None for row in window)
                  and percentile(alternative) != percentile(p["x" if j < 9 else "y"]),
                  f"invalid switch for {sid} at {m}")


def validate_monthly_totals(table, sample):
    """Check row and overall rates against their component groups.

    Values are stored to 0.01 percentage points. Compound the upper and lower
    rounding bounds separately since annualized gross returns combine
    geometrically, while monthly averages and positive shares combine linearly.
    """
    for key in ("all", "row0", "row1", "row2"):
        total = table[key]
        if not total["n"]:
            continue
        parts = [table[f"row{i}" if key == "all" else f"{key[-1]}{i}"] for i in range(3)]
        weights = [(p, p["n"] / total["n"]) for p in parts if p["n"]]
        for field in ("mean", "positive"):
            expected = sum(part[field] * w for part, w in weights)
            check(abs(expected - total[field]) < .01001, f"wrong monthly {field} for {sample}/{key}")
        bounds = []
        for error in (-.00501, .00501):
            gross = math.prod(max(0., 1 + (part["annualized"] + error) / 100) ** w
                              for part, w in weights)
            bounds.append(100 * (gross - 1) + error)
        check(bounds[0] <= total["annualized"] <= bounds[1],
              f"wrong annualized return for {sample}/{key}")


def validate_outcomes(clock):
    # Independent calendar counts. Returns end at t+h+1, transitions at t+h.
    market_end = month(clock["returns_through"])
    check(set(clock["monthly"]) == {"all", "2000"}, "wrong monthly samples")
    for sample, first in (("all", "1973-01"), ("2000", "2000-01")):
        points = [p for p in clock["series"] if p["m"] >= first]
        for h in (1, 3, 6, 12):
            table = clock["monthly"][sample] if h == 1 else clock["outcomes"][sample][str(h)]
            check(set(table) == CELLS | {"all", "row0", "row1", "row2"}, f"wrong groups for {sample}/{h}m")
            for key in table:
                stats = table[key]
                prefix = "" if key == "all" else key.removeprefix("row")
                group = f"{sample}/{h}m/{key}"
                indices = [i for i, p in enumerate(points) if p["z"].startswith(prefix)]
                eligible = [i for i in indices if month(points[i]["m"]) + h + 1 <= market_end]
                n = len(eligible)
                spells = sum(i == 0 or eligible[i - 1] + 1 != v for i, v in enumerate(eligible))
                check((stats["n"], stats["spells"]) == (n, spells), f"wrong sample for {group}")
                if h == 1:
                    check(set(stats) == {"n", "spells", "mean", "annualized", "positive"},
                          f"wrong monthly fields for {group}")
                    returns = [stats["mean"], stats["annualized"]]
                    shares = [stats["positive"]]
                else:
                    # Work backwards to check the forward greedy count.
                    end = len(points) + h
                    disjoint = 0
                    for i in reversed(eligible):
                        if i + h <= end:
                            disjoint += 1
                            end = i
                    check(stats["disjoint"] == disjoint, f"overlap count differs for {group}")
                    equal = stats["runMean"]
                    if n:
                        check(number(equal) and equal >= -100, f"invalid run average for {group}")
                        if spells in (1, n):
                            check(equal == stats["mean"], f"run weighting differs for {group}")
                    else:
                        check(equal is None, f"run average without data for {group}")
                    counts = Counter(points[i+h]["z"] for i in indices if i+h < len(points))
                    check(stats["nextN"] == sum(counts.values()) and
                          stats["next"] == {k: counts[k] for k in CELLS}, f"wrong transitions for {group}")
                    returns = [stats[k] for k in ("p10", "median", "p90", "mean")]
                    shares = [stats[k] for k in ("positive", "beatCash", "drawdown")]
                if not n:
                    check(all(x is None for x in returns + shares), f"empty group has results for {group}")
                    continue
                check(all(number(x) and x >= -100 for x in returns)
                      and (h == 1 or returns[0] <= returns[1] <= returns[2]), f"bad distribution for {group}")
                if h == 1:
                    # Even after rounding, geometric monthly growth cannot
                    # exceed the arithmetic mean of the same monthly returns.
                    gross = max(0., 1 + (stats["annualized"] - .00501) / 100)
                    check(100 * (gross ** (1/12) - 1) <= stats["mean"] + .00501,
                          f"annualized rate exceeds monthly mean bound for {group}")
                for share in shares:
                    percentile(share)
                    check(abs(round(share * n / 100) * 100 / n - share) <= .00501,
                          f"share inconsistent with denominator for {group}")
        validate_monthly_totals(clock["monthly"][sample], sample)


def main(previous, path):
    clock = json.loads(path.read_text())
    feeds = json.loads(path.with_name("feeds.json").read_text())
    audit = json.loads(path.with_name("audit.json").read_text())
    if previous.exists():
        prev = json.loads(previous.read_text())
        for k in ("latest_month", "returns_through", "generated"):
            check(clock[k] >= prev[k], f"{k} went backwards from {prev[k]} to {clock[k]}")
        if prev.get("model") == clock["model"]:
            last = {x["id"]: x["asof"] for group in prev["inputs"].values() for x in group}
            for group in clock["inputs"].values():
                for info in group:
                    check(info["asof"] >= last[info["id"]], f"{info['id']} went backwards")
    growth, inflation = clock["inputs"]["growth"], clock["inputs"]["inflation"]
    inputs = {x["id"]: x for x in growth + inflation}
    check((len(growth), len(inflation), len(inputs)) == (9, 5, 14), "incomplete input list")
    validate_feeds(clock, feeds, inputs)
    validate_history(clock, audit, inputs)
    validate_outcomes(clock)
    print(f"Checks passed: {clock['latest_month']}, {clock['zones'][clock['current']['z']]['name']}")


if __name__ == "__main__":
    try:
        main(*map(Path, sys.argv[1:]))
    except (ValueError, KeyError, IndexError, TypeError, OSError) as exc:
        sys.exit(f"CHECKS FAILED: {exc}")
