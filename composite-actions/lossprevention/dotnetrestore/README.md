# DotnetRestore Composite Action

Set up .NET and the package feeds, start the Sonar scanner and restore `src/` for lossprevention.
This is the shared part of [dotnetbuild](../dotnetbuild/README.md) (services) and [dotnetlibrarybuild](../dotnetlibrarybuild/README.md) (libraries).
Use one of those two rather than this action.

Before this action runs, the code is checked out and `NEXUS-USERNAME` and `NEXUS-PASSWORD` are in the job environment.

## Inputs

| Name                | Required | Default                 | Description                                                |
|---------------------|----------|-------------------------|------------------------------------------------------------|
| `secret-auth`       | Yes      |                         | SECRET_AUTH value from secrets, used by the Sonar scanner. |
| `dotnet-version`    | Yes      |                         | Version of .NET to install (e.g., `8.0.x`).                |
| `sonar-host`        | No       | `https://sonarcloud.io` | Host to use for Sonar scanning.                            |
| `sonar-dotnet-args` | No       |                         | Arguments appended to the dotnet scanner command.          |

## Internal packages

[`nuget.config`](nuget.config) lists the internal package names.
They are restored from the internal feed only, everything else from nuget.org.
If restore cannot find a version of one of them, it may be a fake package or a public one with the same name: check before merging.
The action replaces the runner's user NuGet config with that file, so do not add NuGet sources there before this action.

If an official public package takes over an internal name and you want to use it, check its owner on nuget.org,
move the repositories that still use the internal package (or rename it), and then remove the name from `nuget.config`.
