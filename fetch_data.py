"""Weekly source collection for the Market Cycle Clock. Standard library only.

Run python fetch_data.py data. The local French returns file must stay untracked.
output/feeds.json separates successful checks from data releases and cache use.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

# Required history starts. Earlier records in public tables are intentionally omitted.
START = {
    "INDPRO": "1955-01-01", "PAYEMS": "1955-01-01", "UNRATE": "1955-01-01",
    "W875RX1": "1959-01-01", "CMRMTSPL": "1967-01-01", "HOUST": "1959-01-01",
    "ICSA": "1967-01-07", "GACDFSA066MSFRBPHI": "1968-05-01",
    "NOCDFSA066MSFRBPHI": "1968-05-01", "CPIAUCSL": "1955-01-01",
    "CPILFESL": "1957-01-01", "PPIACO": "1955-01-01", "WTISPLC": "1955-01-01",
    "AHETPI": "1964-01-01", "USREC": "1955-01-01", "FRENCH": "1959-01-01",
}
FRED_IDS = [sid for sid in START if sid != "FRENCH"]
SURVEYS = {"GACDFSA066MSFRBPHI", "NOCDFSA066MSFRBPHI"}
GAPS = {(sid, "2025-10-01") for sid in ("UNRATE", "CPIAUCSL", "CPILFESL")}
FRENCH = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_CSV.zip"
FF_INFO = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_factors.html"
UA = {"User-Agent": "open-cycle-clock/2.0 (+https://theimbalance.net/cycle-clock/)"}
# Days after period end, for monitoring. Slower publications have a longer allowance.
MAX_AGE = {"ICSA": 21, "CMRMTSPL": 105, "FRENCH": 95}


class InvalidFeed(ValueError):
    """Fixed diagnostic text safe to show in the public fetch log."""


def require(ok, reason):
    if not ok:
        raise InvalidFeed(reason)


def atomic_write(path, text):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as f:
        tmp = Path(f.name)
        try:
            f.write(text)
            f.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def get(url):
    for attempt in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=14) as r:
                raw = r.read(8_000_001)
            require(0 < len(raw) <= 8_000_000, "empty or oversized response")
            return raw
        except OSError as err:
            if attempt or (isinstance(err, urllib.error.HTTPError) and err.code < 500 and err.code != 429):
                raise
            time.sleep(2)


def reason(err):
    # Never log request URLs (some contain a private API key) or response contents.
    if isinstance(err, InvalidFeed):
        return str(err)
    if isinstance(err, urllib.error.HTTPError):
        return f"HTTP {err.code}"
    return type(err).__name__


def table_rows(raw, sid):
    page = raw.decode("utf-8-sig")
    field = r'<th\b[^>]*>\s*%s\s*</th>\s*<td\b[^>]*>\s*([^<]*?)\s*</td>'
    ident = re.search(field % "Series ID", page)
    require(ident and ident[1] == sid, "wrong FRED table")
    span = re.search(field % "Date Range", page)
    body = re.search(r'<table\b[^>]*id="data-table-observations"[^>]*>(.*?)</table>', page, re.S)
    require(body and span, "missing observation table")
    rows = re.findall(field % r'(\d{4}-\d{2}-\d{2})', body[1])
    extra = re.search(r'<div id="extra-rows">([^<]*)</div>', page)
    if extra:
        for row in extra[1].strip().split("#"):
            if row.strip():
                day, val = row.strip().split("|")
                rows.append((day, val.strip()))
    require(rows and span[1] == rows[0][0] + " to " + rows[-1][0], "incomplete FRED table")
    return rows


def api_rows(raw, sid):
    result = json.loads(raw)
    rows = result["observations"]
    require(result.get("series_id", sid) == sid and result["count"] == len(rows)
            and result["offset"] == 0, "wrong series or incomplete FRED API result")
    return [(r["date"], r["value"]) for r in rows]


def csv_rows(raw, sid):
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig")))
    header = next(rows)
    if sid == "FRENCH":
        require(header[:3] == ["ym", "mkt", "rf"], "wrong market file")
        for ym, mkt, rf, *_ in rows:  # tolerate legacy cache with extra industry columns
            require(re.fullmatch(r"\d{6}", ym), "invalid market month")
            yield f"{ym[:4]}-{ym[4:]}-01", mkt, rf
    else:
        require(header in (["DATE", sid], ["observation_date", sid]), "wrong FRED CSV")
        yield from rows


def french_rows(raw, sid):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        member, = z.infolist()
        require(member.filename.lower() == "f-f_research_data_factors.csv"
                and member.file_size <= 2_000_000, "unexpected French archive")
        lines = z.read(member).decode("latin-1").splitlines()
    vintage = re.search(r"(\d{6}) CRSP database", lines[0])
    require(vintage, "missing French vintage")
    rows = csv.reader(lines)
    header = ["", "Mkt-RF", "SMB", "HML", "RF"]
    require(any([s.strip() for s in row] == header for row in rows), "missing factor names")
    last = None
    for row in rows:
        if not row or not any(s.strip() for s in row):
            break
        ym, excess, _, _, rf = [s.strip() for s in row]
        require(re.fullmatch(r"\d{6}", ym), "invalid French month")
        last = ym
        if ym >= "195901":
            x, cash = Decimal(excess), Decimal(rf)
            require(x.is_finite() and cash.is_finite() and -99 < x < 100, "invalid market factor")
            yield f"{ym[:4]}-{ym[4:]}-01", f"{x + cash:.2f}", rf
    require(last == vintage[1], "incomplete French monthly data")


def period_after(sid, day):
    if sid == "ICSA":
        return day + timedelta(days=7)
    years, month = divmod(day.month, 12)
    return date(day.year + years, month + 1, 1)


def period_end(sid, day):
    return day if sid == "ICSA" else period_after(sid, day) - timedelta(days=1)


def check_values(sid, values):
    x = values[0]
    require(all(math.isfinite(v) for v in values), "not finite")
    if sid == "FRENCH":
        require(-99 < x < 100 and abs(values[1]) < 10, "implausible monthly return")
    elif sid == "USREC":
        require(x in (0, 1), "invalid recession flag")
    elif sid == "UNRATE":
        require(0 <= x <= 100, "invalid rate")
    elif sid in SURVEYS:
        require(-100 <= x <= 100, "unexpected rate or diffusion index")
    else:
        require(x > 0, "non-positive level")


def validated(rows, sid, today, prior=None):
    """A full history at the source frequency, with missing observations left blank."""
    expected = date.fromisoformat(START[sid])
    data = {}
    for day, *raw in rows:
        if day < START[sid]:
            require(not data, "unordered dates")
            continue
        require(str(expected) == day and expected <= today, "wrong cadence, gap or duplicate")
        require(len(raw) == (2 if sid == "FRENCH" else 1), "wrong column count")
        raw = tuple(v.strip() for v in raw)
        if raw in ((".",), ("",)):
            require((sid, day) in GAPS, "unexpected missing observation")
            raw = ("",)
        else:
            nums = tuple(float(x) for x in raw)
            check_values(sid, nums)
            if prior and prior.get(day) and prior[day][0] and sid in {
                    "INDPRO", "PAYEMS", "W875RX1", "CMRMTSPL", "HOUST", "ICSA",
                    "CPIAUCSL", "CPILFESL", "PPIACO", "WTISPLC", "AHETPI"}:
                require(0.5 <= nums[0] / float(prior[day][0]) <= 2, "unexpected unit change")
        data[day] = raw
        expected = period_after(sid, expected)
    require(data and max(data) >= "2025-01-01", "insufficient history")
    require(sid in SURVEYS or period_end(sid, date.fromisoformat(max(data))) <= today,
            "unfinished period")
    if prior:
        require(max(data) >= max(prior) and all(data[k][0] for k, v in prior.items() if v[0]),
                "dropped previous observations")
    return data


def as_csv(sid, data):
    ff = sid == "FRENCH"
    lines = ["ym,mkt,rf" if ff else f"observation_date,{sid}"]
    for day, vals in data.items():
        period = day[:7].replace("-", "") if ff else day
        lines.append(",".join((period, *vals)))
    return "\n".join(lines) + "\n"


def routes(sid, key):
    if sid == "FRENCH":
        yield "Ken French", FRENCH, french_rows
        return
    if key:
        yield "FRED API", (f"https://api.stlouisfed.org/fred/series/observations?series_id={sid}"
                           f"&file_type=json&observation_start=1955-01-01&api_key={key}"), api_rows
    yield "FRED table", f"https://fred.stlouisfed.org/data/{sid}", table_rows
    yield "FRED CSV", f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=1955-01-01", csv_rows


def collect(sid, data_dir, today, prior, key):
    path = data_dir / ("french_monthly.csv" if sid == "FRENCH" else f"fred/{sid}.csv")
    meta = dict(status="missing", source=None, fetched=None, latest=None, stale=True, gaps=[],
                url=FF_INFO if sid == "FRENCH" else f"https://fred.stlouisfed.org/series/{sid}",
                added=0, revised=0)
    old, errors = {}, []
    if path.exists():
        try:
            raw = path.read_bytes()
            if prior.get("sha256"):
                require(hashlib.sha256(raw).hexdigest() == prior["sha256"], "cache checksum mismatch")
            candidate = validated(csv_rows(raw, sid), sid, today)
            require(max(candidate) >= (prior.get("latest") or ""), "truncated cache")
            old = candidate
        except Exception as err:
            errors.append("cache: " + reason(err))

    for name, url, parser in routes(sid, key):
        try:
            data = validated(parser(get(url), sid), sid, today, old)
            require(max(data) >= (prior.get("latest") or ""), "vintage predates last accepted release")
        except Exception as err:
            errors.append(name + ": " + reason(err))
            continue
        text = as_csv(sid, data)
        if data != old:
            atomic_write(path, text)
        meta.update(status="ok", fetched=str(today), source=name)
        if old:
            meta["added"] = sum(1 for k, v in data.items() if v[0] and not old.get(k, ("",))[0])
            meta["revised"] = sum(1 for k, v in old.items() if v[0] and
                                  tuple(map(float, v)) != tuple(map(float, data[k])))
        elif prior.get("latest"):
            meta.update(added=sum(k > prior["latest"] for k in data), revised=None)
        else:
            meta.update(added=None, revised=None)
        break
    else:
        meta["error"] = ", ".join(errors)
        if not old:
            return meta
        data = old
        meta.update(status="cached", source=prior.get("source", "local cache"), fetched=prior.get("fetched"))
    latest = max(k for k, v in data.items() if v[0])
    age = (today - period_end(sid, date.fromisoformat(latest))).days
    meta.update(latest=latest, stale=age > MAX_AGE.get(sid, 75),
                gaps=[k for k, v in data.items() if not v[0]], sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return meta


def refresh(data_dir, output_dir, key=None):
    now = datetime.now(timezone.utc)
    manifest = output_dir / "feeds.json"
    prior = json.loads(manifest.read_text())["series"] if manifest.exists() else {}
    log, series = [f"Fetch run {now:%Y-%m-%d %H:%M UTC}"], {}
    for sid in START:
        info = collect(sid, data_dir, now.date(), prior.get(sid, {}), key)
        series[sid] = info
        line = f"{sid:18} {info['status']:7} {info['latest']} via {info['source']}"
        if info.get("error"):
            line += " (" + info["error"] + ")"
        log.append(line)
        print(line, flush=True)
        time.sleep(0.2)
    failed = sum(x["status"] != "ok" for x in series.values())
    missing = any(x["status"] == "missing" for x in series.values())
    log.append(f"{len(series) - failed}/{len(series)} sources verified")
    atomic_write(manifest, json.dumps(dict(checked=str(now.date()), series=series), indent=2) + "\n")
    atomic_write(output_dir / "fetch_log.txt", "\n".join(log) + "\n")
    # Missing data or widespread fallback must not reset the age of the published page.
    return 2 if missing or failed > 5 else 0


VINTAGE_IDS = ["PAYEMS", "INDPRO", "HOUST", "UNRATE", "W875RX1", "CMRMTSPL", "AHETPI",
               "CPIAUCSL", "CPILFESL", "PPIACO", "GACDFSA066MSFRBPHI", "NOCDFSA066MSFRBPHI"]


def fetch_vintage(data_dir, key):
    """Optional first-release cross-check, separate from the revised data."""
    for sid in VINTAGE_IDS:
        _, url, _ = next(routes(sid, key))
        try:
            rows = api_rows(get(url + "&output_type=4"), sid)
            data = {}
            for day, val in rows:
                require(str(date.fromisoformat(day)) == day and day not in data, "invalid release dates")
                if val not in (".", ""):
                    check_values(sid, [float(val)])
                    data[day] = (val,)
            require(data and list(data) == sorted(data), "invalid vintage history")
            atomic_write(data_dir / "vintage" / f"{sid}.csv", as_csv(sid, data))
        except Exception as err:
            print(f"vintage {sid} skipped ({reason(err)})")


if __name__ == "__main__":
    out = Path(next((a for a in sys.argv[1:] if not a.startswith("-")), "data"))
    key = os.environ.get("FRED_API_KEY")
    if "--vintage" in sys.argv:
        if not key:
            sys.exit("Set FRED_API_KEY to download first-release data.")
        fetch_vintage(out, key)
    else:
        sys.exit(refresh(out, Path("output"), key))
