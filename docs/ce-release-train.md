# Checkout Engine release train

[`ce-release-train.yml`](../.github/workflows/ce-release-train.yml) takes the standard Checkout Engine
lift pull request from [`ce-dependency-lift.yml`](ce-dependency-lift.md) to the sandbox once a week:

- **Lock** (e.g. Friday 07:00): the open `std-lift` pull request gets the `locked` label and a comment
  `Release train: locked at <sha>`. A pull request with a failed check is not locked.
- **Merge** (e.g. Tuesday 05:00): the locked pull request is squash merged with `[sandbox only]` in the
  subject, e.g. `chore: Update CE to version 53.4.2 [sandbox only] (#1133)`. It merges only when the head
  is still the locked commit, every check on it passed or was skipped, none is running, and there is no
  conflict. Otherwise the lock is removed and nothing is merged that week.

Each run posts one line to Slack, also when there is nothing to lock or merge.

The merge uses the org token (Secret Manager key `github-token`), so the push to the base branch starts
the repository's commit, release and deploy workflows. The deploy workflow must skip production when the
commit message contains `[sandbox only]`; don't use the train in a repository that doesn't.

While a pull request is locked, `ce-dependency-lift` skips automatic lifts and posts that the version is
held. A manual lift (Run workflow) still runs: it replaces the locked pull request and moves the lock to
the new one. A lift skipped during a lock is not caught up; the repository stays on the merged version
until the next Checkout Engine release.

## Usage

```yaml
name: release-train
on:
  schedule:
    - cron: "17 5,6 * * 5"
    - cron: "17 3,4 * * 2"
  workflow_dispatch:
    inputs:
      action:
        description: Lock or merge now
        required: true
        type: choice
        options: [lock, merge]
      dry-run:
        description: Decide and post to Slack, but change nothing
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
      lock-at: Fri 07:00
      merge-at: Tue 05:00
      slack-channel: my-builds-channel
      action: ${{ inputs.action }}
      dry-run: ${{ inputs.dry-run == true }}
    secrets:
      SECRET_AUTH: ${{ secrets.SECRET_AUTH }}
```

## Schedule

GitHub cron runs in UTC, so schedule both UTC hours that can be the local hour. The workflow checks the
local time and acts only in the run that matches `lock-at` or `merge-at`; the other run ends without
doing anything. Minute 17 avoids the busy top of the hour, and a run up to 42 minutes late still matches.
The cron hours are the local hour minus the UTC offset in winter and in summer; if that crosses midnight,
use the UTC day too.

| `Europe/Stockholm` | Winter (CET) | Summer (CEST) | Cron                |
|--------------------|--------------|---------------|---------------------|
| Fri 07:00          | 06:17 UTC    | 05:17 UTC     | `17 5,6 * * 5`      |
| Tue 05:00          | 04:17 UTC    | 03:17 UTC     | `17 3,4 * * 2`      |

GitHub can delay or drop scheduled runs. A missing weekly Slack line means the run didn't happen; run it
by hand with Run workflow.

A manual run with `action` skips the clock. It defaults to a dry run, which reads everything and posts
the result with a `[dry run]` prefix, but doesn't label, comment or merge.

## Inputs

| Input           | Default            | Description                                                      |
|-----------------|--------------------|------------------------------------------------------------------|
| `lock-at`       | (required)         | When to lock, as `Day HH:00`, e.g. `Fri 07:00`.                  |
| `merge-at`      | (required)         | When to merge, as `Day HH:00`, e.g. `Tue 05:00`.                 |
| `slack-channel` | (required)         | The Slack channel to post to.                                    |
| `timezone`      | `Europe/Stockholm` | The time zone of `lock-at` and `merge-at`.                       |
| `action`        |                    | `lock` or `merge` to run it now. Empty on scheduled runs.        |
| `dry-run`       | `false`            | Decide and post, but change nothing.                             |

## Secrets

| Secret        | Description                                                       |
|---------------|-------------------------------------------------------------------|
| `SECRET_AUTH` | Service account key for Secret Manager (`github-token`) and Slack. |
