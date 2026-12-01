---
name: aws-session-start
description: Go/no-go checklist before an AWS work session on the friend's account (identity guard, leftover check, tools, Docker, journal entry). Read-only; never starts billable resources.
disable-model-invocation: true
---

# AWS session start (read-only)

Each Bash call runs in a fresh shell, so chain `source ./env.sh && …` in the same command.

1. **Identity guard:** `source ./env.sh && echo ok`. It must print the masked account and the versions.
   On any `ERROR`, stop and report: NO-GO.
2. **Leftovers:** `source ./env.sh && ./scripts/check-leftovers.sh`. It must end with `RESULT: nothing left. ✅`.
   If not: NO-GO. Show the list and propose `make cleanup`, which needs the user's explicit go.
3. **Tools:** `aws --version`, `eksctl version`, `kubectl version --client`, `helm version --short`,
   `terraform version`, and `docker info` (only for sessions that build the image).
4. **Plan:** ask for the session goal and the time available. Remind them:
   - the stack costs ~0.28 $/h;
   - cleanup takes ~20 min;
   - NO-GO if less than 1 h is free.
5. **Journal:** add an entry at the top of the "Entries" section of `docs/JOURNAL.md` (date, start time UTC,
   who, goal). No account ID.
6. Print **GO** or **NO-GO** with the reasons, then list the next commands (e.g. `make cluster`) for the user
   to approve. Do **not** run any of them yourself.
