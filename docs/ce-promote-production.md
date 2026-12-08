# Checkout Engine production promotion

Two workflows take last week's Checkout Engine version to production:

- [`ce-promote-select.yml`](../.github/workflows/ce-promote-select.yml) picks the release. Last week's
  lift must carry the `production` label; the release is the newest sandbox release on the base branch,
  which contains that lift and anything merged after it.
- [`ce-promote-production.yml`](../.github/workflows/ce-promote-production.yml) deploys a given sha to
  production and records it.

Between them the caller runs its own sandbox deploy workflow for the same sha, which ends with the sandbox
smoke test. The sandbox smoke test decides production: it is deployed only when it passes, because more
changes can have been merged since the lift went to sandbox.

Without the label nothing is promoted, so removing the label from the merged lift keeps that week out of
production. Reverting a lift? Also remove its production label. Only a scheduled run deploys production; Run
workflow redeploys the release to sandbox and runs the sandbox smoke test, nothing more. There is no manual
rollback. During a [freeze period](#freeze-periods) nothing is deployed.

## Before you call it

- Name the runs of your deploy workflow `deploy <sha>`, and make it callable with `sha` and `image`, see
  [Sandbox deploy workflow](#sandbox-deploy-workflow).
- In one change, remove the production job from your deploy workflow and set
  `production-label: production` on [`ce-dependency-lift.yml`](ce-dependency-lift.md), so every lift pull
  request gets the label. Production deploys outside these workflows write no record, so the production
  gate compares against an older release and can deploy a downgrade.
- Alert on failed and cancelled runs with a `workflow_run` watcher on the caller, like `send-slack.yml` in
  synsam-checkout-engine. Set `slack-channel` if you also want a line when a release is promoted.

## Gates

A run goes through these in order:

1. **Freeze.** Today, in Europe/Stockholm, is inside one of the `freeze-periods`: green, nothing deployed,
   on scheduled and manual runs alike. A malformed period: the run fails, nothing deployed.
2. **Last week's lift.** The newest merged pull request with `lift-label` has the `label` and was merged at
   least `min-age-days` ago. No lift, no label, or too recent (a newer lift is on sandbox, so it waits a
   week): green, nothing deployed. One exception fails the run: on a scheduled run, the newest lift was
   merged less than a day ago while the lift before it is labelled and not in production. Then the release
   train merged before the promotion ran and last week would be missed silently.
3. **Sandbox release.** The newest run of `deploy-workflow` named `deploy <sha>`, whatever its result, among
   its 20 newest runs. That sha must contain the lift's merge commit. No such run, or it doesn't contain
   the lift: the run fails, nothing deployed.
4. **Production.** The sha is compared with the last GitHub deployment record for the `production`
   environment, which `ce-promote-production.yml` writes after each deploy. Identical or older: green,
   nothing deployed. Newer, or no record yet: next gate.
5. **Sandbox smoke test.** The select outputs the sha on every run. The caller deploys it to sandbox with its
   deploy workflow, which runs the sandbox smoke test. A failure: the run fails, production is not touched.
6. **Schedule.** Only a `schedule` run goes on to production. Re-runs (`run_attempt` above 1) skip sandbox
   and production, so a stale selection is never deployed; the next scheduled run tries again.
7. **Deploy.** Each service in `services` is deployed with `extenda/actions/cloud-deploy@v0` and
   `GCLOUD_AUTH_PROD`, image `<image>:<sha>`, at most `max-parallel` at a time. Each service has its own
   concurrency group, `production-deploy-<service>`.
8. **Record.** A `production` deployment record for the sha, which gate 4 reads next time. With
   `slack-channel` set, it then posts `Promoted to production: <commit link>`.

If the sandbox smoke test, the deploy or the record fails, the run fails. The 06:37 run tries again; if the
release train has merged a new lift by then, gate 2 fails the run so the missed week is not silent.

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
`Production is frozen from <start> to <end>. Nothing is deployed.` Sandbox deploys from the release train
go on as usual. After the freeze, the next scheduled run applies the normal gates, so it promotes only if
the newest lift is labelled and old enough.

Keep the periods in a repository variable, so a freeze can be set or lifted without a commit (in a
Checkout Engine repository every master commit releases and deploys). synsam-checkout-engine passes
`freeze-periods: ${{ vars.PRODUCTION_FREEZE }}` and sets `PRODUCTION_FREEZE` under Settings, Secrets and
variables, Actions, Variables. Setting the variable needs admin access to the repository and leaves no git
history.

## Emergencies

There is no manual deploy or rollback in these workflows, by design. Roll back an emergency outside them,
by rolling back the services in the production project. The record then stays ahead of what runs, so the
same release is not deployed again; the next newer one is.

There is no path for an urgent fix yet. Once a repository uses these workflows, a fix reaches production
only with the next labelled lift a week later. A fix deployed outside the workflows writes no record, so a
later promotion can undo it. The planned way is the hotfix lane (SRT-1535). It is not built yet.

## Sandbox deploy workflow

The sandbox release gate reads the run name, not the run's commit: a `repository_dispatch` run always has
the base branch head as its commit, which can be a later merge than the image it deployed. Name the runs
after the sha they deploy, and let the promotion call the workflow with a sha and image:

```yaml
name: deploy
run-name: deploy ${{ github.event.client_payload.sha }}
on:
  repository_dispatch:
    types: [deploy-release]
  workflow_call:
    inputs:
      sha:
        required: true
        type: string
      image:
        required: true
        type: string

concurrency: cloud-deploy
```

Use `${{ inputs.sha || github.event.client_payload.sha }}` (and the same for `image`) in its jobs, and pass
the sha on to the sandbox smoke test so it checks out the same commit. The workflow-level `concurrency`
also applies when the promotion calls it, so a promotion and a release train deploy to sandbox wait for
each other. Don't put the same group on the caller: GitHub cancels a called workflow whose group is
already held by its caller.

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

jobs:
  select:
    uses: extenda/shared-workflows/.github/workflows/ce-promote-select.yml@v0
    permissions:
      contents: read
      pull-requests: read
      actions: read
      deployments: read
    with:
      freeze-periods: ${{ vars.PRODUCTION_FREEZE }}

  sandbox:
    needs: select
    if: needs.select.outputs.sha != '' && github.run_attempt == 1
    uses: ./.github/workflows/deploy.yaml
    permissions:
      contents: read
      id-token: write
    with:
      sha: ${{ needs.select.outputs.sha }}
      image: eu.gcr.io/extenda/my-checkout-engine:${{ needs.select.outputs.sha }}
    secrets: inherit

  production:
    needs: [select, sandbox]
    if: github.event_name == 'schedule' && github.run_attempt == 1
    uses: extenda/shared-workflows/.github/workflows/ce-promote-production.yml@v0
    permissions:
      contents: read
      id-token: write
      deployments: write
    with:
      sha: ${{ needs.select.outputs.sha }}
      services: '["nodes/checkout-api/cloud-deploy.yaml", "nodes/referencedata-service/cloud-deploy.yaml"]'
      image: eu.gcr.io/extenda/my-checkout-engine
    secrets:
      SECRET_AUTH: ${{ secrets.SECRET_AUTH }}
      GCLOUD_AUTH_PROD: ${{ secrets.GCLOUD_AUTH_PROD }}
```

Tuesday 03:37 UTC runs before a 04:07 release train, so last week's version goes to production and this
week's to sandbox the same morning. A lift merged at about 04:17 is 6 days and 23 hours old at 03:37 the
next Tuesday, hence the default `min-age-days: 6`. The sandbox deploy and smoke test take about ten minutes,
so they are done before the train merges. The 06:37 run is a backup for a dropped or failed run.

## Inputs

`ce-promote-select.yml`:

| Input             | Default       | Description                                                                 |
|-------------------|---------------|-----------------------------------------------------------------------------|
| `lift-label`      | `std-lift`    | The label of the lift pull requests.                                        |
| `label`           | `production`  | The newest merged lift must have this label.                                |
| `min-age-days`    | `6`           | Days the newest merged lift must have been on sandbox.                      |
| `deploy-workflow` | `deploy.yaml` | The sandbox deploy workflow file, with runs named `deploy <sha>`.           |
| `freeze-periods`  |               | Frozen periods, one `YYYY-MM-DD YYYY-MM-DD` per line. Empty: no freeze.     |

Output: `sha`, the release to deploy. Empty when nothing is promoted.

`ce-promote-production.yml`:

| Input           | Default    | Description                                                              |
|-----------------|------------|--------------------------------------------------------------------------|
| `sha`           | (required) | The commit to deploy and record.                                         |
| `services`      | (required) | A JSON array of the production service definitions.                     |
| `image`         | (required) | The image without tag. The tag is `sha`.                                 |
| `max-parallel`  | `2`        | How many services deploy at the same time.                               |
| `slack-channel` |            | A Slack channel to tell when a release is promoted. Empty posts nothing. |

| Secret             | Description                                                   |
|--------------------|---------------------------------------------------------------|
| `SECRET_AUTH`      | Service account key for Secret Manager, the deploy and Slack. |
| `GCLOUD_AUTH_PROD` | Service account key for the production project.               |
