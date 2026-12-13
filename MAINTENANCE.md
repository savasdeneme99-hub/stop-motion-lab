# Maintenance plan

This is a public preview. The current main branch and latest preview are the maintenance targets. The schedule below is a review plan with no guaranteed response time.

| When | Maintainer checks | Evidence |
| --- | --- | --- |
| Every pull request | Review scope, licensing, data flow and test coverage. Run CI. | Passing checks and review notes |
| Weekly | Triage regressions, prioritize data loss and credential exposure, review dependency updates. | Reproducible issues and reviewed updates |
| Monthly | Rebuild the base and full environments on Apple Silicon. Check CLI login and image output discovery. | Record OS, Python and CLI versions with results |
| Before a release | Run the checklist below and document known limitations. | Versioned tag, notes and checksums |

## Release checklist

- Start from a fresh clone. Verify both installation modes and the launcher. Run the commands in [Contributing](CONTRIBUTING.md).
- Generate a short silent clip. Check mouth stability, camera drift, project reopening and pause/resume. Confirm FFprobe reports H.264 at 1920 × 1080.
- Test a narrated clip using approved audio. Check timing, intelligibility and the last frame. Test missing credentials and unavailable optional models.
- Check the staged file list and release attachments for secrets, personal paths, metadata and rights. Keep project data and models outside version control.
- Update the changelog, both guides and any compatibility notes. Tag the reviewed commit. Verify downloads and checksums using a signed-out session. Disclose skipped checks.

## Regression handling

Reproduce with synthetic data. Preserve user projects before testing a fix. Add a regression test and publish a patch release. If a release risks data loss, flag it immediately and direct users to a known working tag. Avoid rewriting published tags. For disclosures follow [Security](SECURITY.md).
