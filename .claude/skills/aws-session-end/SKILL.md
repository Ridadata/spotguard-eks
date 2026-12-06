---
name: aws-session-end
description: End an AWS work session safely: save measurements, run the verified cleanup after the user's explicit go, confirm nothing is left, update the journal.
disable-model-invocation: true
---

# AWS session end

1. **Measurements first:** remind the user to save screenshots. Offer to run `./scripts/availability-report.sh <t0>`
   for each test t0 of the session (read-only), and copy the measured values into `docs/RESULTS.md` (use `/record-results`).
2. **Cleanup — needs an explicit "go":** ask, then run
   `source ./env.sh && ASSUME_YES=1 ./scripts/99-cleanup.sh`
   (end of project: `--all`, only if the user asks for it).
3. The output **must** end with `RESULT: nothing left. ✅`. If it ends with ❌:
   - list what remains;
   - propose a targeted fix (each one needs a go);
   - run `source ./env.sh && ./scripts/check-leftovers.sh` again;
   - **never** call the session closed while anything remains.
4. **Journal** (`docs/JOURNAL.md`): end time UTC, duration, estimated cost (duration × 0.28 $ + 0.15 $),
   issues met and how they were solved, cleanup result. No account ID.
5. Suggest committing the journal and results on a `docs/` branch. `results/` itself is never committed; masked copies of its exports go to `docs/data/<session>/raw/exports/`.
