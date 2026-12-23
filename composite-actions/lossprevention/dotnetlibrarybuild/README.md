# DotnetLibraryBuild Composite Action

Build, test and analyze lossprevention libraries using .NET.
It builds no container image and logs in to no Google Cloud project for deployment.
Creating the release and publishing the package stay in the library's workflow.

## Usage

```yaml
- name: Build and test
  id: build
  uses: extenda/shared-workflows/composite-actions/lossprevention/dotnetlibrarybuild@master
  with:
    secret-auth: ${{ secrets.SECRET_AUTH }}
    dotnet-version: '8.0.x'
    # Optional:
    sonar-host: 'https://sonarcloud.io'
    sonar-dotnet-args: '/d:sonar.exclusions=.claude/**'
```

## Inputs

| Name                     | Required | Default                 | Description                                                  |
|--------------------------|----------|-------------------------|--------------------------------------------------------------|
| `secret-auth`            | Yes      |                         | SECRET_AUTH value from secrets.                              |
| `dotnet-version`         | Yes      |                         | Version of .NET to install (e.g., `8.0.x`).                  |
| `sonar-host`             | No       | `https://sonarcloud.io` | Host to use for Sonar scanning.                              |
| `sonar-dotnet-args`      | No       |                         | Arguments appended to the dotnet scanner command.            |
| `package-source-mapping` | No       | `true`                  | Restore [internal packages](../dotnetrestore/README.md#internal-packages) from the internal feed only and everything else from nuget.org. Set to `false` to switch off. |

## Outputs

| Name      | Description                                                        |
|-----------|--------------------------------------------------------------------|
| `version` | The composed version string that the package was built with.       |

## Features

- Checks out code and sets up .NET.
- Restores dependencies from the internal feed and nuget.org.
- Builds `src/` in Release with the composed version.
- Runs tests with coverage.
- Runs SonarCloud analysis.

## Notes

- Restore fails on NU1603, when a requested package version is not found and another one would be used instead.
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
