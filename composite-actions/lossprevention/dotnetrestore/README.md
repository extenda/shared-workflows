# DotnetRestore Composite Action

Set up .NET and the package feeds, start the Sonar scanner and restore `src/` for lossprevention.
This is the shared part of [dotnetbuild](../dotnetbuild/README.md) (services) and [dotnetlibrarybuild](../dotnetlibrarybuild/README.md) (libraries).
Use one of those two rather than this action.

## Usage

From another action in this repository:

```yaml
- name: Restore
  uses: $/composite-actions/lossprevention/dotnetrestore
  with:
    secret-auth: ${{ inputs.secret-auth }}
    dotnet-version: ${{ inputs.dotnet-version }}
```

`$/` is this repository at the commit that is running, so a branch of the calling action uses the same branch of this one.

Before this action runs:

- The code is checked out.
- `NEXUS-USERNAME` and `NEXUS-PASSWORD` are in the job environment (`extenda/actions/gcp-secret-manager`).

## Inputs

| Name                     | Required | Default                 | Description                                                  |
|--------------------------|----------|-------------------------|--------------------------------------------------------------|
| `secret-auth`            | Yes      |                         | SECRET_AUTH value from secrets, used by the Sonar scanner.   |
| `dotnet-version`         | Yes      |                         | Version of .NET to install (e.g., `8.0.x`).                  |
| `sonar-host`             | No       | `https://sonarcloud.io` | Host to use for Sonar scanning.                              |
| `sonar-dotnet-args`      | No       |                         | Arguments appended to the dotnet scanner command.            |
| `package-source-mapping` | No       | `true`                  | Restore [internal packages](#internal-packages) from the internal feed only and everything else from nuget.org. Set to `false` to switch off. |

## Internal packages

These package IDs are restored from the internal feed only, in every repository that uses `dotnetbuild` or `dotnetlibrarybuild`:

- `HiiRetail.*`
- `Testcontainers.Spanner`

The list is `INTERNAL_PACKAGES` in [`action.yml`](action.yml).
Restore fails when a requested version of one of them is not on the internal feed, also when nuget.org has it.

If an official public package takes over one of these names and you want to use it:

1. Check that the package on nuget.org comes from the expected owner.
2. Check which repositories still use the internal package of that name. After the removal that name is restored from nuget.org only, so first move them to the public package or rename the internal one.
3. Remove the name from `INTERNAL_PACKAGES` and from the list above.

## Notes

- Restore fails on NU1603, when a requested package version is not found and another one would be used instead. Setting `package-source-mapping` to `false` does not switch this off.
- The Sonar scanner is started before the restore. The calling action runs the analysis after its build and tests.
