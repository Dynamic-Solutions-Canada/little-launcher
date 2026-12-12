---
name: release
description: Release a new version of Little Launcher: approve the notes, bump the version, tag, push, and check the GitHub Release and Store draft CI creates. Use when asked to release, ship or tag a version. Do not use for local dev builds (use the desktop skill).
---

# Release

Goal: a tagged version on `main` whose CI runs have created the GitHub Release (with the Linux AppImage) and a Microsoft Store draft from approved notes. Invoking this skill authorises its own commit, tag and push; it still stops for the three things below. Background is in [docs/versioning.md](../../../docs/versioning.md).

Stop for exactly these:

- **Notes approval.** Show the exact notes and wait for the maintainer, or someone the maintainer has delegated release approval to, to approve or edit them before any file changes. Approval of one draft does not carry to a later release.
- **A dirty tree or a moved branch.** Uncommitted changes, or `HEAD` not equal to `origin/main`. Report it; never commit unrelated work with the release.
- **Failed evidence.** A red `npm run validate`, `npm run verify:desktop` or CI run. Report the failure; do not retry around it.

Steps:

1. Check the tree: `git fetch origin`, then `git status` is clean and `git rev-parse HEAD` equals `git rev-parse origin/main`. Then run `node /development/_standards/scripts/check-newest-kits.mjs` (KIT-6). It stops the release while a shared kit is behind its newest tag: take that tag first, as its own commit following the kit's release notes. Only when the maintainer asks to ship an urgent fix behind, add `--allow-behind "<reason>"` and repeat the reason in the report.
2. Choose the version (semver, three parts) and read the range since the last tag: `git log --oneline $(git describe --tags --abbrev=0)..HEAD`. A Store update needs a version newer than any package already handed to Partner Center, not only newer than the last tag. Draft the `en-US` notes as user-facing bullets only, with no heading and no disclosure line (CI adds both), then the six translations (`es-ES`, `fr-FR`, `de-DE`, `zh-CN`, `pt-BR`, `ja-JP`) using the terms in `Shared/Localization/`. The Canadian identities reuse `en-US` and `fr-FR`; they get no files. Each file stays under 1,500 characters (the Microsoft Store limit). Check the range for UI changes that make a screenshot stale, or a new feature that deserves one (LIST-13): compare against `store-assets/manifest.json`, and when one is stale recapture every affected shot in every listing locale, plus the hero and the README and web set, with the commands in `store-assets/README.md`, and show them for approval with the notes. Say so when none are stale. STOP for approval.
3. After approval, write `release-notes/<version>.md` and `release-notes/<version>.<identity>.md` for the six translations, and set `<Version>` in `Directory.Build.props` (the only version string). Run `npm run validate` and `npm run verify:desktop`.
4. Commit only those files, plus any approved screenshots, with the subject `Bump version to v<version>`.
5. Tag and push together: `git tag -a v<version> -m "Little Launcher <version>"`, then `git push --atomic origin main v<version>`.
6. Watch the "Build and Package" run for the tag (`gh run list --workflow build-msix.yml`, then `gh run watch <id> --exit-status`). Check that the Release is titled `Little Launcher <version>`, its body is the `en-US` notes, then "Get it", then the AI disclosure line, that it is marked Latest, and that it carries exactly `LittleLauncher-<version>-linux-x64.AppImage` and `SHA256SUMS` (no Windows build).
7. Watch the "Publish to Microsoft Store" run for the same tag (`gh run list --workflow store-publish.yml`). It uploads a draft with the notes and stops (REL-7); take the draft ID from its summary.
8. Submit the draft yourself, without being asked, once step 9's website changes are live (Ryan's standing instruction for every app): run "Publish to Microsoft Store" manually on the tag with `submit_draft` set to the draft ID and `no_commit` false (`gh workflow run store-publish.yml --ref v<version> -f submit_draft=<id> -f no_commit=false`), watch it to the end, and check its submit job reports the submission in Certification. If it fails, report the failing job; do not retry around it. The apps-promo catalog entry, when the listing name, blurb or icon changed, goes to the maintainer.
9. Update the website yourself, without being asked (REL-9, D-133). In `/development/dynamic-solutions-website`, compare `little-launcher.php`, `privacy/little-launcher.php` and `images/little-launcher/` with this release: its notes, the listing's tagline and short description (`store-assets/microsoft/listings.json`), the Store screenshots, and anything the app now stores, sends or listens for ("Where data lives" in `docs/development.md`, and `docs/sync.md`). Update whatever no longer matches, following that repo's `AGENTS.md` (`./dev/lint.sh`, the local preview, product names, policy URLs that never move), commit, push, and deploy as its "Deploying" section says, then check the live pages. A privacy change goes live before step 8 submits the draft.

Report: the version, the commit and tag, who approved the notes, each CI run's result with its link, the Release link, the Store draft ID, what changed on the website and its commit (or that nothing needed to), and the Store submission ID and its status, and what is left for the maintainer (the promo catalog when it applies).
