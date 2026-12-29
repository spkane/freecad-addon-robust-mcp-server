# Recover an interrupted release

Use this runbook when a component workflow fails, leaves a draft or stops
before the compatibility inventory is updated. For normal preparation,
candidate testing and publication, follow the [release procedure](releasing.md).

## If a channel fails

1. Pause subsequent releases. Inspect the failed job, the tagged commit,
   workflow artifacts and GitHub draft. Record the version and expected
   digests. Never move or reuse a published tag.
2. Check every applicable channel directly. For a server, check Docker Hub,
   PyPI or TestPyPI, GitHub Releases and the separate documentation workflow.
   For a workbench, check GitHub Releases and the stable `released` branch
   where applicable. A candidate Docker tag alone proves no promotion. A
   release image can be public even if Python publication failed.
3. Compare the published bytes or image digest to the candidate. If a draft
   exists, follow [CAM recovery](#recovering-an-interrupted-cam-release)
   before retrying any jobs. Otherwise rerun only missing jobs that preserve
   the verified artifacts. Never replace an immutable Python version. If any
   artifact is wrong or unverifiable, stop publication, follow the affected
   registry's correction or withdrawal process, and use a fresh version and tag.
4. If a pending run was displaced, wait for the active release to finish and
   check for inventory changes before rerunning. A stale tagged inventory
   requires a new tag from updated `main`. Record the recovery and repeat the
   [post-publication checks](releasing.md#close-the-release), including the
   FreeCAD 1.x sketch regression against the installed server package.

## Recovering an interrupted CAM release

**A workflow restart cannot resume a staged workbench release.**
Both the gate and the workbench publication job run
[`manage_cam_inventory check`](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/scripts/manage_cam_inventory.py)
before staging. It rejects drafts carrying `cam-gate-v1.json`, even for a
retired tag. The server staging job has the same restriction. The later
`check-current` compares only the checked-out inventory with reviewed
`main`. It cannot verify a draft or its assets.

### Verify the interrupted run

1. Stop competing publication attempts. Record the draft ID, tag, commit,
   original workflow run, successful CAM job and tested companion version
   in the recovery issue. Preserve the receipt, draft assets and original
   build artifacts. Check for other unresolved drafts or inventory changes.
2. Download the staged files and compare them byte for byte with the
   successful run's artifacts. Require exactly one server wheel or one
   workbench ZIP, as applicable. Check that the receipt has `version` 1,
   the same `tag` and `asset`, and a `sha256` matching both the downloaded
   file and GitHub's asset digest. Verify the source distribution or
   tarball separately. The receipt covers only the wheel or ZIP.
3. From a clean checkout of the original tag, run
   `uv run python -m scripts.manage_cam_inventory check-current`.
   For a stable workbench, repeat the [released branch checks](releasing.md#stable-workbench-release-branch)
   and compare the ZIP with the tagged source using
   `uv run python -m scripts.verify_released_workbench archive VERSION DIRECTORY`,
   substituting the bare version and directory containing the ZIP.
4. Record the channel checks and obtain maintainer review of the proposed
   action. Stop if the gate evidence, inventory, tag, branch or bytes differ
   or cannot be verified. Keep the evidence and follow the withdrawal path.

### Finish a verified partial publication

- **Workbench.** A maintainer can edit the existing GitHub draft. Confirm
  the tag, release notes, prerelease flag, ZIP, tarball and receipt match
  the verified run. Recheck the inventory and stable branch immediately
  before publishing that same draft. Keep the original assets and receipt.
- **Server.** Check Docker Hub, then the intended Python index, then GitHub
  in [publication order](releasing.md#publication-order). Record which
  channels are complete, absent or partial before choosing a retry.
  [GitHub also reruns dependent jobs](https://docs.github.com/en/rest/actions/workflow-runs#re-run-a-job-from-a-workflow-run).
  Retrying container promotion can trigger Python publication, GitHub
  release publication and the inventory proposal. Verify the entire
  downstream sequence is safe **before** restarting any job.

    1. **Published.** Compare both versioned image tags to the tested
       digest. For a stable release also check the expected `latest`
       promotion. Compare the wheel and source distribution on PyPI or
       TestPyPI to the original files. Skip completed channels.
    2. **Absent.** Confirm directly in Docker Hub that neither versioned
       tag exists, or on the intended Python index that the normalized
       version has no release or files. A failed lookup or an access
       error does not prove absence. Start the retry at the missing
       channel's failed job in the original run only if its prerequisites
       succeeded, the inventory is unchanged and the tested artifacts
       remain available. Never rerun staging. Check each channel again
       after the run, including any dependent jobs that started automatically.
    3. **Partial or uncertain.** If only some tags or files exist, a
       digest differs, or the retry would overwrite an existing artifact,
       stop. Resolve the discrepancy under maintainer review or follow
       the withdrawal procedure.
    4. **Only GitHub remains.** Once both upstream channels are verified,
       a maintainer can complete the existing draft with the original
       source distribution, wheel, receipt, release notes and correct
       prerelease flag.

Download the published files again, verify the receipt and digests, and
[reconcile the inventory](#reconcile-the-inventory). A manually published
draft does not complete the failed workflow's inventory job.

### Withdraw a staged release

1. Record why the release cannot proceed, every affected channel and the
   disposition of any public artifacts. Complete the applicable registry
   corrections or withdrawals. Preserve the tag and the archived evidence.
2. Obtain maintainer sign-off on the exact draft ID and tag. Verify that
   publication has stopped and that this release is still a draft. Only
   then remove the withdrawn draft in GitHub Releases. Keep the Git tag.
   Never remove a receipt alone to clear the gate.
3. Record the outcome and run `uv run python -m scripts.manage_cam_inventory check`
   from current `main`. Resolve any outstanding inventory differences before
   preparing a new version and tag. A published GitHub release requires
   separate review. Never delete it as part of draft cleanup.

### Reconcile the inventory

For a published CAM-capable release missing its receipt, restore the receipt
only when the original successful gate and exact published asset are
verifiable. Otherwise correct or withdraw the affected publication and
prepare a fresh, fully tested version.

Retry the inventory job if eligible. If it pushed a branch but could not
open a PR, review `automation/cam-inventory-<tag>` against current `main`.
For manual publication or a stale proposal, create a branch from current
`main` and run `uv run python -m scripts.manage_cam_inventory update --tag TAG`
with the full published tag. Check every change to `cam-compatibility.toml`
against the verified asset names and digests. Open and merge the reviewed
inventory PR before the next release. Retire a supported version only by
[explicit policy change](releasing.md#close-the-release).
