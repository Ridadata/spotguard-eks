---
name: record-results
description: Turn the output of a test run (availability report, kubectl nodeclaims/nodes/events, Karpenter logs, values the user reads from Grafana) into rows of docs/RESULTS.md. Use right after tests T1 to T6.
---

# Record test results

Rules:

- Use **only** values present in the output the user provides or that you read from a read-only command.
  Leave every other cell empty. **Never estimate or invent** a measurement.
- Times are UTC (`HH:MM:SS`, as printed by the probe and Karpenter). Compute delays in seconds (e.g.
  t2 − t0) and show the two inputs in your reply so the user can check them.
- One row per run (T2 run 1, run 2, ...). Keep the existing rows; do not overwrite measured values.
- No account IDs, ARNs or e-mail addresses in the file. Node names (`ip-…ec2.internal`) are fine.
- Availability = succeeded / total requests from `availability-report.sh`, with 2 decimals.
- After editing, show the updated table and remind the user to save the matching screenshots.
