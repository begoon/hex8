# Releasing hex8

Releases go to [PyPI](https://pypi.org/project/hex8/) from GitHub Actions
(`.github/workflows/publish.yml`) when a `v*` tag is pushed. PyPI trusts the
workflow through a trusted publisher (repo `begoon/hex8`, workflow `publish.yml`,
environment `pypi`), so no tokens are needed.

## Keeping the changelog

Every user-visible change adds a line under `## [Unreleased]` in `CHANGELOG.md`
(sections `Added`, `Changed`, `Fixed`, `Removed`) in the same commit or PR as the change.

## Steps

1. Start from a clean, up-to-date `main` with green CI:

   ```sh
   git switch main && git pull
   just format && just test
   ```

2. Pick the version (semver): `patch` for fixes, `minor` for new features,
   `major` for breaking CLI changes. Bump it in `pyproject.toml`, the only place
   the version lives (`hex8 --version` reads the package metadata):

   ```sh
   uv version --bump minor     # or patch / major; also updates uv.lock
   uv version                  # prints the new version
   ```

3. Update `CHANGELOG.md`:
   - rename `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD` and add a fresh empty `## [Unreleased]` above it;
   - update the link references at the bottom:

     ```
     [Unreleased]: https://github.com/begoon/hex8/compare/vX.Y.Z...HEAD
     [X.Y.Z]: https://github.com/begoon/hex8/compare/vPREV...vX.Y.Z
     ```

4. Check the package builds and runs:

   ```sh
   just build
   uvx --from dist/hex8-X.Y.Z-py3-none-any.whl hex8 --version
   ```

5. Commit, tag and push:

   ```sh
   git commit -am "chore(release): vX.Y.Z"
   git tag vX.Y.Z
   git push origin main vX.Y.Z
   ```

6. Watch the publish run and verify the release:

   ```sh
   gh run watch $(gh run list -w publish -L 1 --json databaseId -q '.[0].databaseId')
   uvx --refresh hex8 --version
   ```

7. Create the GitHub release from the changelog section:

   ```sh
   gh release create vX.Y.Z --title vX.Y.Z --notes "$(awk '/^## \[X.Y.Z\]/{f=1;next} /^## \[/{f=0} f' CHANGELOG.md)"
   ```

If the publish job fails, fix it on `main`, delete the tag (`git push origin :vX.Y.Z && git tag -d vX.Y.Z`)
and tag again; PyPI never accepts the same version twice, so if the upload itself succeeded bump to the next patch.
