# Checkout Engine release train

[`ce-release-train.yml`](../.github/workflows/ce-release-train.yml) takes the standard Checkout Engine
lift pull request from [`ce-dependency-lift.yml`](ce-dependency-lift.md) to the sandbox once a week:

- **Lock** (default Friday): the open `std-lift` pull request gets the `locked` label, unless a check on
  it failed.
- **Merge** (default Tuesday): the `locked` label is removed and the pull request is squash merged with
  `[sandbox only]` in the subject, e.g. `chore: Update CE to version 53.4.3 [sandbox only] (#1135)`.
  It merges only when every check passed or was skipped, none is running, and there is no conflict.

Every lock or merge run writes its result as one line in the run summary. A refused lock or merge fails
the run, so GitHub emails whoever last changed the caller's schedule; nothing is merged that week.

The merge uses the org token (Secret Manager key `github-token`), so the push to the base branch starts
the repository's commit, release and deploy workflows. The deploy workflow must skip production when the
commit message contains `[sandbox only]`; don't use the train in a repository that doesn't.

To take a merged lift on to production a week later, use [`ce-promote-production.yml`](ce-promote-production.md).

While a pull request is locked, `ce-dependency-lift` skips automatic lifts with a notice. A manual lift
(Run workflow) still runs: it replaces the locked pull request and moves the label to the new one.
A lift skipped during a lock is not caught up; the repository stays on the merged version until the
next Checkout Engine release.

## Usage

Run it daily; it acts only on `lock-day` and `merge-day` (UTC) and ends at once on other days.

```yaml
name: release-train
on:
  schedule:
    - cron: "17 5 * * *"
  workflow_dispatch:
    inputs:
      action:
        description: Lock or merge now
        required: true
        type: choice
        options: [lock, merge]
      dry-run:
        description: Decide, but change nothing
        required: false
        default: true
        type: boolean

permissions:
  contents: read
  id-token: write

jobs:
  train:
    uses: extenda/shared-workflows/.github/workflows/ce-release-train.yml@v0
    with:
      action: ${{ inputs.action }}
      dry-run: ${{ inputs.dry-run == true }}
    secrets:
      SECRET_AUTH: ${{ secrets.SECRET_AUTH }}
```

05:17 UTC is 06:17 in Stockholm in winter and 07:17 in summer. GitHub can delay or drop scheduled runs;
if one is missing, run it by hand with Run workflow.

A manual run with `action` ignores the day. It defaults to a dry run, which decides and writes the result
with a `[dry run]` prefix but doesn't label or merge. To try the whole train without waiting, run `lock`
and then `merge` by hand with dry run off.

With `every-weeks: 2` the train locks every second week: in weeks where the count of Mondays since
1 January 1970 divides by 2, e.g. 4 and 18 December 2026 and 1 January 2027 for a Friday lock. On the
other lock days it logs `action: none (off week)`. Merge days still run, and merge only what is locked.

With `approve: true` and the two Extenda Platform Bot secrets, the merge first approves the pull request
as `extenda-platform-bot[bot]`, after the checks passed, pinned to the commit they passed on. The merge
itself still uses the org token. It refuses a pull request with a commit by anyone other than the lift
author (`devops_team@extenda.se`). Anyone with push access can set that author email, so this stops a hand
fix on a lift, not a deliberate attempt.

The bot is not the pull request author, so its approval is expected to count as the required review on a
protected base branch. This is still to be verified on the first protected repository; if it doesn't
count, the bot needs the tf-github `allow_auto_merge` bypass. On a repository that requires branches to be
up to date before merging, GitHub refuses the merge when the base branch moved after the lift pull request
was opened; the approval doesn't change that.

```yaml
    with:
      approve: true
    secrets:
      SECRET_AUTH: ${{ secrets.SECRET_AUTH }}
      EXTENDA_BOT_APP_ID: ${{ secrets.EXTENDA_BOT_APP_ID }}
      EXTENDA_BOT_PRIVATE_KEY: ${{ secrets.EXTENDA_BOT_PRIVATE_KEY }}
```

## Inputs

| Input         | Default | Description                                                        |
|---------------|---------|--------------------------------------------------------------------|
| `lock-day`    | `Fri`   | The day (UTC) to lock, `Mon` to `Sun`.                             |
| `merge-day`   | `Tue`   | The day (UTC) to merge, `Mon` to `Sun`.                            |
| `action`      |         | `lock` or `merge` to run it now. Empty on scheduled runs.          |
| `dry-run`     | `false` | Decide and report, but change nothing.                             |
| `every-weeks` | `1`     | Lock only every Nth week. A manual lock ignores it.                |
| `approve`     | `false` | Approve the pull request as the Extenda Platform Bot before merge. |

## Secrets

| Secret                    | Description                                                     |
|---------------------------|-----------------------------------------------------------------|
| `SECRET_AUTH`             | Service account key for Secret Manager (`github-token`).        |
| `EXTENDA_BOT_APP_ID`      | Extenda Platform Bot app ID, needed with `approve: true`.       |
| `EXTENDA_BOT_PRIVATE_KEY` | Extenda Platform Bot private key, needed with `approve: true`.  |
