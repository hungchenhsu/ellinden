# Releasing a preview

How the owner publishes a `0.1.0-pre-alpha.N` preview. The decisions are in
[ADR-0030](adr/0030-preview-release-packaging.md),
[ADR-0031](adr/0031-third-party-licenses-in-releases.md),
[ADR-0032](adr/0032-image-packages-are-public-from-the-first-push.md) and
[ADR-0033](adr/0033-minimal-container-images.md).

Two workflows do the work:

- [release-build.yml](../.github/workflows/release-build.yml) builds the
  archives and images, and runs the Compose
  end-to-end check on both image platforms from the release's own Compose file.
  It has a read-only token. It also runs on pull requests that change it.
- [publish.yml](../.github/workflows/publish.yml) runs only on `main`. It calls
  the first workflow, waits for approval in the `preview-release` environment,
  and then pushes the images, attests everything, creates a draft release and
  tags the images.

## Before a release

1. Every item under "Before distribution" in
   [self-host-packaging.md](self-host-packaging.md#before-distribution) is done.
2. A pull request sets the workspace version in `Cargo.toml` and `Cargo.lock`
   and updates `release/preview-notes.md`.
3. The latest run of every workflow on `main` is green, the security advisories
   included.
4. If anything that the publish job runs has changed since the job last ran, here
   or in a rehearsal, it has been rehearsed again. A pull request cannot test that
   job, and a failure after the push costs a version.
5. For the first release only: the owner's
   [packages](https://github.com/hungchenhsu?tab=packages) include no `ellinden`
   or `ellinden-enroute`. The workflow might not be able to push to a package that
   it did not create.

To rehearse, copy the repository to a public scratch repository with the same
settings. Change `REPOSITORY`, `IMAGE_ELLINDEN` and `IMAGE_ENROUTE` in both
workflows, replace the repository name in `release/preview-notes.md`, say in the
notes and the README that it is a rehearsal, and follow this page there. **With the
image names unchanged, the rehearsal would publish to the real packages.** Leave out the other workflows,
and if the scratch repository already has the version, set the next one there.

The last rehearsal was on 2026-12-24, with the files of commit `f2263cd` under the
version `0.1.0-pre-alpha.2`. Every step passed, a second run for the same version was
refused, and the published release was verified and started on amd64 and arm64.
The first, on 2026-12-23 at `863cbef`, also refused a run without the environment.

## Publish a preview

1. Start the "Publish preview" workflow on `main` with the version as input.
2. When the build is green, read the release notes in the run's summary, then
   approve the deployment to `preview-release`. **Approving publishes the
   images:** they are public as soon as the job pushes them, a few minutes before
   the release, and a public package cannot be made private again. Approve only
   with time to finish the steps below. This is the last step that can be refused
   without abandoning the version.
3. Check that the draft release's assets match the `SHA256SUMS` that the run
   attested. The run has already compared them:

   ```sh
   gh release download "v$VERSION" --repo hungchenhsu/ellinden --dir release-check
   cd release-check
   sha256sum --check SHA256SUMS
   gh attestation verify SHA256SUMS --repo hungchenhsu/ellinden \
     --signer-workflow hungchenhsu/ellinden/.github/workflows/publish.yml \
     --source-ref refs/heads/main
   ```

4. Run `docker logout ghcr.io`, then check that both images can be read by digest
   with `docker buildx imagetools inspect`. If one cannot, make its package public
   in its settings on GitHub.
5. Publish the draft release straight away. This creates the Git tag. The images
   are already public, so do not wait.
6. Still signed out of `ghcr.io`, pull both images by digest and start the release's
   Compose file.

7. In a pull request, point the commands in `README.md`, its translation and
   `docs/quickstart.md` at the new version, and correct any other text that names the
   old one.

## Abandon a version

Abandon the version if the publish job stops once its push step has started, or
if step 3 above finds a difference. The run's summary says whether the push
had started. Never run the job again:

1. Delete the draft release, if there is one.
2. Straight away, because they are public, delete every version of both packages
   that the run pushed, tagged or not, and its attestations on the repository's
   attestations page. Their entries in the public transparency log cannot be
   deleted.
3. Add the version, the date and the reason to `release/abandoned-versions.txt`
   in a pull request, and set the workspace version to the next `N`. Do not skip
   this: a job that stopped between the push and the draft leaves nothing that
   the next run would notice.

If it stopped before the push step, start a new run for the same version.

A problem found after the draft release was published is fixed in the next `N`.
The published version stays as it is.

## Repository settings

ADR-0030 relies on these settings, which are not in the repository. Read them
back before each release.

- The `preview-release` environment: the owner is the required reviewer and may
  approve their own run, administrators cannot bypass it, and only `main` can
  use it.
- Two rulesets for `v*` tags: only the repository administrator role creates
  them, and nobody moves or deletes them.
- Immutable releases are on.
- `main` cannot be deleted or force-pushed by anyone. It takes changes through
  pull requests that pass `Signed-off-by`, `Rust (ubuntu-24.04)`,
  `Rust (macos-15)` and `License policy` and have no open conversation; the owner, as administrator, can
  bypass this rule.
- The default workflow token is read-only.

```sh
R=repos/hungchenhsu/ellinden
gh api $R/environments/preview-release
gh api $R/environments/preview-release/deployment-branch-policies
for id in $(gh api $R/rulesets --jq '.[].id'); do gh api $R/rulesets/$id; done
gh api $R/immutable-releases
gh api $R/branches/main/protection
gh api $R/actions/permissions/workflow
```

The environment, the tag rulesets and immutable releases were set on 2026-12-23,
and these settings were last read back on 2026-12-27. The same rulesets were tried on
2026-12-23 on a scratch repository with immutable releases: a workflow's token could
create a draft release, but neither a `v*` tag nor a published release. After the
owner published the draft, its tag could not be moved or deleted, and its assets
could not be changed.
