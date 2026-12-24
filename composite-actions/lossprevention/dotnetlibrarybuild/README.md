# DotnetLibraryBuild Composite Action

Build, test and analyze lossprevention libraries using .NET.
It builds no container image and logs in to no Google Cloud project for deployment.
Creating the release and publishing the package stay in the library's workflow.

## Inputs

| Name                | Required | Default                 | Description                                       |
|---------------------|----------|-------------------------|---------------------------------------------------|
| `secret-auth`       | Yes      |                         | SECRET_AUTH value from secrets.                   |
| `dotnet-version`    | Yes      |                         | Version of .NET to install (e.g., `8.0.x`).       |
| `sonar-dotnet-args` | No       |                         | Arguments appended to the dotnet scanner command. |

## Notes

- Restore fails on every warning, except vulnerability warnings (NU1901 to NU1904) and failing to fetch the vulnerability data (NU1900). Projects that set `TreatWarningsAsErrors` still fail on those.
- Some package names are restored from the internal feed only, see [dotnetrestore](../dotnetrestore/README.md#internal-packages).
- The secrets stay in the job environment after this action, so later steps can use `NUGET-API-KEY`.

## Example Workflow

```yaml
name: Commit

on: [push]

permissions:
  contents: write
  id-token: write

jobs:
  build:
    if: startsWith(github.ref, 'refs/tags') == false
    runs-on: ubuntu-latest
    steps:
      - name: Build and test
        uses: extenda/shared-workflows/composite-actions/lossprevention/dotnetlibrarybuild@master
        with:
          secret-auth: ${{ secrets.SECRET_AUTH }}
          dotnet-version: '8.0.x'

      - name: Create Release
        if: github.ref == 'refs/heads/master'
        uses: extenda/actions/conventional-release@v0
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}

      - name: Publish package
        run: |
          dotnet nuget push **/*.nupkg --source "https://repo.extendaretail.com/repository/nuget-hosted/" --api-key ${{ env.NUGET-API-KEY }}
```
