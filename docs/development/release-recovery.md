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
3. Compare the published bytes or image digest to the candidate. If all
   published artifacts match, fix the cause and rerun only the missing jobs
   when safe. Never replace an immutable Python version. If any artifact is
   wrong or unverifiable, stop publication, follow the affected registry's
   correction or withdrawal process, and use a fresh version and tag.
4. If a pending run was displaced, wait for the active release to finish and
   check for inventory changes before rerunning. A stale tagged inventory
   requires a new tag from updated `main`. Record the recovery and repeat the
   [post-publication checks](releasing.md#close-the-release), including the
   FreeCAD 1.x sketch regression against the installed server package.

## Recovering an interrupted CAM release

The gate rejects unresolved staged drafts before checking retirements.
Do not delete a draft or add its tag to the retirement list to bypass this
check. A receipt identifies the tested artifact. It cannot establish that
every channel received that artifact.

1. Compare the draft's `cam-gate-v1.json` tag, asset name and SHA-256 with
   the staged server wheel or workbench ZIP and the successful CAM job's
   exact artifact. Confirm which companion component the gate used.
2. For a published CAM-capable release with a missing receipt, restore a
   receipt only if the original successful gate and exact published asset
   can be verified. Otherwise correct or withdraw the affected publication
   and prepare a fresh, fully tested version.
3. For a verified partial release, complete only missing publication steps
   through the workflows. Confirm that the published draft retains both
   the matching receipt and the asset. For an intentional withdrawal, first
   resolve every channel and record the decision. Remove the withdrawn draft
   only through a reviewed recovery procedure. An alternative for a verified
   artifact is to finish publication and formally retire it by inventory PR.
4. Retry the inventory job. If PR creation failed after the branch was
   pushed, open the PR from `automation/cam-inventory-<tag>` against `main`.
   Compare the proposed changes with current `main`. Regenerate a stale
   proposal from the current branch and review the diff. Verify the exact
   asset and digest and merge the reviewed PR before the next release.
