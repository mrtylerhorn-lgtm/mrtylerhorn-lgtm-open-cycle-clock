# Refresh and recovery

The weekly workflow runs on Saturdays at 00:47 UTC. For a manual run choose **Actions → Weekly update → Run workflow** on the main branch. The site builder in `econ-productivity-uplift` picks up the latest published edition on its daily deploy. To release immediately after a successful refresh, run **Deploy theimbalance.net** in that repository.

## Before publishing

Copy `output/clock.json` to `prev_clock.json` if it exists. Follow the build sequence in [README.md](README.md) from the project root. A key is optional. With `FRED_API_KEY` set the collector tries the official API first. The optional `--vintage` command stores separate initial releases locally. Published results use the revised series.

Confirm the tests and the output gate pass. Inspect the latest month, rank, sensitivity and return date on `docs/index.html`. The public fragment includes the same data as the standalone page. Commit source changes and updated files under `data/fred`, `output` and `docs` together. Leave the local market file and optional vintage downloads untracked.

## If a run fails

1. Inspect the workflow log and `output/fetch_log.txt`. A failed fetch may retain the last validated snapshot with a cached label. A missing feed, widespread failures, an unexpectedly stale series or invalid output blocks replacement. An unsuccessful run can update the fetch log alone.
2. Check the official release dates and source documents before changing a validator. Missing observations stay blank. Verify any newly documented gap with the source before extending the allowlist. Preserve the calendar frequency and the prior snapshot.
3. If the market source is unavailable on a clean runner, wait for it to recover and rerun. The source archive is downloaded for each clean build.
4. If publication fails, keep the last good edition. Re-run the weekly job after correcting the cause and check the live page's collection date, economic reading and market endpoint. The public page flags a missed check after ten days.
