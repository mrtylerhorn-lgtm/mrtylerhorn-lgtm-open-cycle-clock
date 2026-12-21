"""Build the fragment for The Imbalance and an independent static edition."""
import argparse
import html
import json
from pathlib import Path


def build(args):
    data = json.loads(Path(args.clock).read_text())
    audit = json.loads(Path(args.audit).read_text())
    feeds = json.loads(Path(args.clock).with_name("feeds.json").read_text())
    if audit["model"] != data["model"] or audit["latest_month"] != data["latest_month"]:
        raise ValueError("Rebuild the audit for the current clock")
    data["switches"] = [audit["switches"][p["m"]] for p in data["series"]]
    data["checked"] = feeds["checked"]
    data["feeds"] = {sid: {k: info[k] for k in ("url", "status", "stale", "latest", "fetched")}
                     for sid, info in feeds["series"].items()}
    if args.prev and Path(args.prev).exists():
        prev = json.loads(Path(args.prev).read_text())
        if prev.get("model") == data["model"] and prev["generated"] != data["generated"]:
            data["previous"] = {"date": prev["generated"], "m": prev["latest_month"],
                                "x": prev["current"]["x"], "y": prev["current"]["y"]}
    current = data.pop("current")
    name = data["zones"][current["z"]]["name"]
    summary = (f"{current['m']} · {name}. Growth ranked at {current['x']:.1f} and inflation "
               f"pressure at {current['y']:.1f} on a 0–100 historical scale. "
               f"U.S. stock returns through {data['returns_through']}.")
    web = Path("web")
    page = (web / "template.html").read_text().replace("<!--css-->", (web / "clock.css").read_text())
    page = page.replace("<!--js-->", (web / "clock.js").read_text()).replace("<!--snapshot-->", html.escape(summary))
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    page = page.replace("/*model*/null", payload)
    if args.standalone:
        page = ("""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Market Cycle Clock · The Imbalance</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Source+Serif+4:ital,wght@0,400;0,600;1,600&amp;family=Inter:wght@400;500;600;700&amp;family=IBM+Plex+Mono:wght@400;500&amp;display=swap">
</head><body><main class="occ">""" + page + "</main></body></html>\n")
    path = Path(args.out)
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(page)
    print("Wrote", path, len(page.encode()), "bytes")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--clock", default="output/clock.json")
    ap.add_argument("--audit", default="output/audit.json")
    ap.add_argument("--prev")
    ap.add_argument("--out", default="output/cycle_clock.html")
    ap.add_argument("--standalone", action="store_true")
    build(ap.parse_args())
