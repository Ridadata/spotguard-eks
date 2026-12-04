---
name: aws-session-start
description: Go/no-go checklist before an AWS work session on the project account (aws login session, identity guard, leftover check, tools, Docker, journal entry). Read-only; never starts billable resources.
disable-model-invocation: true
---

# AWS session start (read-only)

Each Bash call runs in a fresh shell, so chain `source ./env.sh && …` in the same command. On Windows, run
the commands in WSL on the working copy (`wsl.exe -d Ubuntu -- bash -s` with a heredoc).

1. **Sign-in:** `AWS_PROFILE=ensah aws sts get-caller-identity --query Arn --output text` must end with
   `:user/<IAM user>`. If it fails, the `aws login` session expired (12 h): ask the user to run
   `aws login --profile ensah-login --remote` in their own terminal. Never run it, never export credentials.
2. **Identity guard:** `source ./env.sh && echo ok`. It must print the masked account and the versions.
   On any `ERROR`, stop and report: NO-GO.
3. **Leftovers:** `source ./env.sh && ./scripts/check-leftovers.sh`. It must end with `RESULT: nothing left. ✅`.
   If not: NO-GO. Show the list and propose `make cleanup`, which needs the user's explicit go.
4. **Tools:** `aws --version` (≥ 2.32), `eksctl version`, `kubectl version --client`, `helm version --short`,
   `terraform version`, and `docker info` (only for sessions that build the image).
5. **Plan:** ask for the session goal and the time available. Remind them:
   - the stack costs ~0.28 $/h;
   - cleanup takes ~20 min;
   - NO-GO if less than 1 h is free.
6. **Journal:** add an entry at the top of the "Entries" section of `docs/JOURNAL.md` (date, start time UTC,
   who, goal). No account ID.
7. Print **GO** or **NO-GO** with the reasons, then list the next commands (e.g. `make cluster`) for the user
   to approve. Do **not** run any of them yourself.
