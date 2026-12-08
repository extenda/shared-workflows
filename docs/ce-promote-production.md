# Checkout Engine production promotion

[`ce-promote-production.yml`](../.github/workflows/ce-promote-production.yml) deploys a release to
production after it has been on sandbox for a week. It picks the newest merged pull request with the
`production` label, usually a lift from [`ce-dependency-lift.yml`](ce-dependency-lift.md) merged by the
[release train](ce-release-train.md), and deploys the image of its merge commit.

Without the label nothing is promoted, so removing the label from a merged pull request keeps that
release out of production. Reverting a lift? Also remove its production label. There is no manual
deploy or rollback: a manual run only previews. During a [freeze period](#freeze-periods) nothing is
promoted.

Other pull requests, such as fixes or config changes, reach production only inside the next labelled lift,
whose merge commit contains them, or when you add the label to them by hand.

## Before you call it

- Name the runs of your deploy workflow `deploy <sha>`, see [Sandbox deploy workflow](#sandbox-deploy-workflow).
- In one change, remove the production job from your deploy workflow and set
  `production-label: production` on [`ce-dependency-lift.yml`](ce-dependency-lift.md), so every lift pull
  request gets the label. Production deploys outside this workflow write no record, so the production gate
  compares against an older release and can deploy a downgrade.
- Alert on failures with a `workflow_run` watcher on the caller, like `send-slack.yml` in
  synsam-checkout-engine. Set `slack-channel` if you also want a line when a release is promoted.

## Gates

A run goes through these in order:

1. **Freeze.** Today, in Europe/Stockholm, is inside one of the `freeze-periods`: green, nothing deployed,
   on scheduled and manual runs alike. A malformed period: the run fails, nothing deployed.
2. **Label and age.** The newest merged pull request with `label`, merged at least `min-age-days` ago.
   None: green, nothing deployed.
3. **Production.** The merge commit is compared with the last GitHub deployment record for the
   `production` environment, which this workflow writes after each deploy. Identical or older: green,
   nothing deployed. Newer, or no record yet: next gate.
4. **Sandbox.** A successful run of `deploy-workflow` named `deploy <merge sha>`, among its 100 newest
   successful runs. None: the run fails, nothing deployed.
5. **Week on sandbox.** That run finished at least `min-age-days` ago, so a re-run that turned green late
   still gets the full time on sandbox. Too recent: green, nothing deployed.
6. **Schedule.** Only a `schedule` run deploys. Any other run writes what the schedule would deploy to the
   run summary and stops.
7. **Deploy.** Each service in `services` is deployed with `extenda/actions/cloud-deploy@v0` and
   `GCLOUD_AUTH_PROD`, image `<image>:<merge sha>`, at most `max-parallel` at a time. Each service has its
   own concurrency group, `production-deploy-<service>`.
8. **Record.** A `production` deployment record for the merge commit, which gate 3 reads next time. If
   the deploy or the record fails, the run fails and the next scheduled run tries again. With
   `slack-channel` set, it then posts `Promoted to production: <title> (<short sha>) <pull request>`.

## Freeze periods

`freeze-periods` lists the periods when nothing goes to production, one per line: the first and last frozen
day, both included, as Europe/Stockholm dates.

```text
2026-12-18 2027-01-06
2027-06-22 2027-06-28
```

Empty lines are skipped. Any other line that isn't two dates in this form, with the first day on or before
the last, fails the run with an error that names the line, so a typo never silently lifts a freeze.

On a frozen day every run stops at the first gate with the notice
`Production is frozen from <start> to <end>. Nothing is deployed.` Sandbox deploys go on as usual; they
are not part of this workflow. After the freeze, the next scheduled run applies the normal gates, so it
promotes the newest labelled release that is old enough.

Keep the periods in a repository variable, so a freeze can be set or lifted without a commit (in a
Checkout Engine repository every master commit releases and deploys). synsam-checkout-engine passes
`freeze-periods: ${{ vars.PRODUCTION_FREEZE }}` and sets `PRODUCTION_FREEZE` under Settings, Secrets and
variables, Actions, Variables. Setting the variable needs admin access to the repository and leaves no git
history.

## Emergencies

There is no manual deploy or rollback in this workflow, by design. Roll back an emergency outside it, by
rolling back the services in the production project. The record then stays ahead of what runs, so the
same release is not deployed again; the next newer labelled lift is.

There is no path for an urgent fix yet. Once a repository uses this workflow, a fix reaches production
only with a labelled pull request after a week on sandbox. A fix deployed outside the workflow writes no
record, so a later promotion of an older merge can undo it. The planned way is the hotfix lane (SRT-1535),
for example a second caller with `label: hotfix` and `min-age-days: 0`. It is not built yet.

## Sandbox deploy workflow

The sandbox gate matches the run name, not the run's commit: a `repository_dispatch` run always has the
base branch head as its commit, which can be a later merge than the image it deployed. Name the runs of
the deploy workflow after the sha it deploys:

```yaml
name: deploy
run-name: deploy ${{ github.event.client_payload.sha }}
on:
  repository_dispatch:
    types: [deploy-release]
```

Releases whose sandbox run came before this name can't be promoted. The gate reads only the 100 newest
successful runs, so a release with more than 100 green sandbox deploys after it can't be promoted either.

## Usage

```yaml
name: promote-production
on:
  schedule:
    - cron: "37 3 * * 2"
    - cron: "37 6 * * 2"
  workflow_dispatch:

permissions:
  contents: read
  id-token: write

jobs:
  promote:
    uses: extenda/shared-workflows/.github/workflows/ce-promote-production.yml@v0
    permissions:
      contents: read
      id-token: write
      pull-requests: read
      actions: read
      deployments: write
    with:
      services: '["nodes/checkout-api/cloud-deploy.yaml", "nodes/referencedata-service/cloud-deploy.yaml"]'
      image: eu.gcr.io/extenda/my-checkout-engine
      freeze-periods: ${{ vars.PRODUCTION_FREEZE }}
    secrets:
      SECRET_AUTH: ${{ secrets.SECRET_AUTH }}
      GCLOUD_AUTH_PROD: ${{ secrets.GCLOUD_AUTH_PROD }}
```

Tuesday 03:37 UTC runs before a 04:07 release train, so last week's merge goes to production and this
week's to sandbox the same morning. A lift merged at about 04:17 is 6 days and 23 hours old at 03:37 the
next Tuesday, hence the default `min-age-days: 6`. The 06:37 run is a backup for a dropped or failed run;
when the first one worked it finds the release already in production.

To label every lift pull request automatically, set `production-label: production` on
`ce-dependency-lift.yml`.

## Inputs

| Input             | Default       | Description                                                                 |
|-------------------|---------------|-----------------------------------------------------------------------------|
| `services`        | (required)    | A JSON array of the production service definitions.                        |
| `image`           | (required)    | The image without tag. The tag is the merge commit sha.                     |
| `label`           | `production`  | Only merged pull requests with this label are promoted.                     |
| `min-age-days`    | `6`           | Days a merged pull request must have been on sandbox.                       |
| `deploy-workflow` | `deploy.yaml` | The sandbox deploy workflow file, with runs named `deploy <sha>`.           |
| `max-parallel`    | `2`           | How many services deploy at the same time.                                  |
| `slack-channel`   |               | A Slack channel to tell when a release is promoted. Empty posts nothing.    |
| `freeze-periods`  |               | Frozen periods, one `YYYY-MM-DD YYYY-MM-DD` per line. Empty: no freeze.     |

## Secrets

| Secret             | Description                                                   |
|--------------------|---------------------------------------------------------------|
| `SECRET_AUTH`      | Service account key for Secret Manager, the deploy and Slack. |
| `GCLOUD_AUTH_PROD` | Service account key for the production project.               |
