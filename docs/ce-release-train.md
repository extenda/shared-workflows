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

## Inputs

| Input       | Default | Description                                                |
|-------------|---------|------------------------------------------------------------|
| `lock-day`  | `Fri`   | The day (UTC) to lock, `Mon` to `Sun`.                     |
| `merge-day` | `Tue`   | The day (UTC) to merge, `Mon` to `Sun`.                    |
| `action`    |         | `lock` or `merge` to run it now. Empty on scheduled runs.  |
| `dry-run`   | `false` | Decide and report, but change nothing.                     |

## Secrets

| Secret        | Description                                              |
|---------------|----------------------------------------------------------|
| `SECRET_AUTH` | Service account key for Secret Manager (`github-token`). |
