# Website deployment and recovery

The Pages workflow prepares one complete site before publishing it. Its recovery
archive contains every product page, asset, numbered guide and original Javadoc
file. A failed build never reaches the Pages deployment job. Deployments are
serialised; a newer run does not cancel an active publication.

This tooling prepares and checks deployment inputs. It does not establish that
hosting activation and rollback have been qualified. That requires the isolated
exercise below and its independently verified run and public-response evidence.

## Develop the next renderer with production frozen

While `production-freeze.json` is present, ordinary builds test the current
renderer and run `python verify_frozen.py`. The script rebuilds the approved
site in a temporary checkout with its original deployment controls. The
workflow skips uploads and deployment, including manual deploy requests.
Explicit rollback still uses the normal recovery checks.

Pin the deployed source commit and the SHA-256 of the public
`site-deployment.json`. Take `catalogueSha256` from the matching public
`documentation-deployment.json`. The previous renderer included temporary
absolute paths in that field. After checking the whole rebuilt inventory,
the comparison substitutes just that field in memory and requires the original
site manifest hash. It leaves both receipts and files untouched.

Changes to production controls or product inputs fail verification. Remove
the freeze in the reviewed PR that activates the next numbered edition or
an approved site refresh. The new activation must pin the exact renderer.
Never use a squash merge that drops a referenced renderer commit.

## Enable versioned documentation

Until `documentation-production.json` is added, the ordinary product site is built.
Once that file has appeared in the branch history, removing it fails preparation.
The deployment guard also refuses to replace an already activated documentation
site with an ordinary product-only build.

The production control file has these fields:

- `format`: `1`.
- `activation`: relative JSON `path` and independently retained `sha256` of the
  core release tool's approved activation record.
- `handoff`: exact public GitHub release `url` and `sha256` of the complete
  `zooglass-VERSION-documentation-handoff.zip` asset.
- `stage`: `numbered` or `latest`.
- `previousSiteManifestSha256`: the expected current public
  `site-deployment.json` hash; `null` only when that file does not yet exist.
- `latestApproval`: `null` for numbered publication. Latest promotion requires a
  relative JSON `path` and independently retained `sha256` of the core tool's
  latest approval, including numbered public verification and actual hosting
  qualification evidence.

All editions come from the pinned handoff; production builds cannot omit the old
catalogue. The activation record supplies publication state without rewriting any
content bundle. Before deployment, the guard compares the current public manifest
with the retained predecessor, or reconciles an already-observed exact target.
A different public deployment stops the workflow for investigation.

The latest approval permanently identifies the verified numbered deployment. It is
not rewritten for ordinary product-page maintenance. For a later update under the
same activation, retain that approval and set `previousSiteManifestSha256` to the
current latest site's exact manifest hash. The guard permits this only while the
activation and latest version remain unchanged. A new activation must pass through
numbered publication first; numbered publication must preserve the current latest.

Commit the reviewed control files and code before preparing an artifact:

```sh
.venv/bin/python deployment.py prepare \
  --output dist --recovery .docs-cache/recovery
```

Preparation downloads only the explicitly pinned public handoff. For an offline
build, provide `--handoff-archive /path/to/retained-handoff.zip`; its hash is still
checked. It never downloads Java or builds the service. The output includes
`site-deployment.json` with the complete file inventory. The recovery directory
contains deterministic `site.zip` and `archive-receipt.json`.

Retain the archive and receipt in the release journal outside expiring CI storage,
including the previous deployment's archive **before** approving a replacement.
The workflow's `site-recovery` artifact lasts 90 days; this is a convenient transfer
copy, not permanent recovery storage. The core release process must separately
verify public pages and original Javadoc before advancing official latest.

## Restore a retained site

The `Website` workflow's `rollback` operation takes the previous successful
production run ID, its independently retained archive hash and the expected current
public manifest hash. It verifies that the origin is a successful main-branch run
of this repository's Pages workflow with a successful deployment job, then restores
its complete archive without rendering. A failed, foreign, incomplete or expired
origin is rejected. The current-state guard prevents an old rollback request from
replacing a newer unrecognised deployment.

Local restoration works independently of CI retention:

```sh
.venv/bin/python deployment.py restore \
  --archive /path/to/site.zip --receipt /path/to/archive-receipt.json \
  --sha256 RETAINED_ARCHIVE_HASH --source RECORDED_WORKFLOW_COMMIT \
  --output restored-site
```

After the CI copy expires, preserve and use this verified local artifact through an
explicitly reviewed publication path; do not fabricate a successful origin run or
bypass the workflow's origin checks. Recovery receipts distinguish the workflow
checkout from the original content build commit. Restoring a site preserves its
archive hash and does not claim it was rebuilt from newer source.

## Qualify the actual Pages boundary

The inactive template
[pages-qualification.yml](.github/workflow-templates/pages-qualification.yml) belongs
in `.github/workflows/pages.yml` of an **explicitly authorised isolated repository**.
A GitHub environment name is not an isolated website. The template deliberately
lives outside this repository's active workflows and cannot publish here.

Use the reviewed website tools unchanged, record their hashes and the template hash,
and run these phases serially on the isolated Pages URL:

1. `a`: publish fixture A, retain its complete recovery archive, and observe all files.
2. `failed-b`: deliberately fail before artifact upload; observe that A remains.
3. `b`: publish fixture B; observe B and its retained historical fixture page.
4. `rollback-a`: restore the original A archive by retained run ID and independent
   hash, then observe every A file again.

`deployment_qualification.py observe` compares public bytes to an extracted,
independently pinned retained artifact:

```sh
.venv/bin/python deployment_qualification.py observe \
  --base-url https://sproates.github.io/APPROVED-ISOLATED-REPOSITORY/ \
  --site /path/to/verified-a-site --output /path/to/a-public-observation.json
```

Record the actual run, attempt, source, workflow, deployment and archive identities
alongside each observation. The core hosting qualifier checks those records against
GitHub and the final public rollback response. A local fixture or green build alone
cannot clear that gate. Successful complete-artifact activation does not imply
simultaneous cache convergence for every visitor.
