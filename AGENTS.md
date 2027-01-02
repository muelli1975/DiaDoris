# DiaDoris repository guidance

Preserve the agreed simple vertical four-track design, using the shared
Stereo-Tools Nachtgold palette. Track groups have ordinary subcolumns; detailed
editing belongs in Properties or the title editor. Do not add zoom animation.

Only Track 1 determines show duration. Photo transitions are centered around
nominal boundaries without shortening the sum of slide durations. Video inserts
currently use cuts at their boundaries, with fades inside the selected range.

Keep preview and export on the same composition model. Preserve image alpha
until final composition and preserve the geometry of the stereo pair. The inherited TransCora
core is a pinned dependency; do not casually edit its established processing math.

Public default documentation is English, with German in README_DE.md. UI strings
must be available in German and English. Distinguish planned from tested features.

Tests and Windows packaging run through Actions. Never publish a GitHub release
unless the user explicitly requests it. Build artifacts are appropriate for tests.

## Agreed decisions and application startup

Treat Christoph's explicit decisions as requirements for implementation, test builds and releases. Preserve their intent when choosing tools or languages. Before editing, check the relevant agreements. Before building, check the actual diff, entry point and build command against them. If a concrete technical obstacle requires a departure, explain the conflict and obtain Christoph's agreement before implementing it.

Follow the windowed PyInstaller build in `scripts/build_windows.py`. Introducing an additional application starter, wrapper or bootstrap process requires Christoph's prior agreement in any language.

In UI text, documentation and release notes, call the images in a stereo pair "linkes Halbbild" and "rechtes Halbbild" in German and "left view" and "right view" in English.

## Branch policy

- Keep `main` at the current published version. Use one shared `development/<version>` branch for the next version and, only when needed, at most one `maintenance/<version>` branch per older version still being maintained.
- Before starting work, identify the existing branch for the intended version and verify its source state. Reuse it even if it has an older name. If the correct branch is unclear, ask Christoph before creating another one.
- Commit individual fixes, documentation and help changes on the appropriate version branch. Run tests, package checks and releases from that same branch or its exact commit. Do not create separate branches for these tasks.
- Leave historical and completed test branches untouched. Present cleanup candidates and obtain Christoph's explicit approval before deleting any branch.

## Release notes

Compare each release with the previous public version, including maintenance updates. Describe what users can now do and which visible problems were fixed. For a first release, explain what the program does. Write the German section first and the English section second in the same file, docs/releases/<version>.md. Use this file for the public release description. Put implementation parameters and individual preset settings in the technical documentation unless Christoph explicitly asks to include them. Preserve essential installation instructions and verified download references.

Review each item in both languages before publishing or updating a release. Keep it only if it helps someone choose a package, decide whether to update, install or use the program, or understand a visible change. Describe the result in concrete terms. For example, say that interrupted model downloads can resume. Leave out descriptions of the downloader and its certificate checks.

Unless Christoph explicitly requests them, keep bundled script names, processing internals, CPU/GPU task allocation, logging, signing details, cosmetic changes and build or test reports in technical documentation. Keep practical requirements, limitations, necessary steps, required notices and warnings about changes to settings or possible data loss. Omit vague maintenance summaries and repeated explanations of the download table.

Keep download links and checksums together in the download section. Verify any package source link against the build records for the published files, including after package replacements. Correct outdated links and remove duplicate references. When editing the wording alone, leave release files, checksums and tags unchanged.

## Native package checks before release

Run the packaged application on every offered operating system and architecture. The first visible window must have its final geometry and controls. Use the existing release workflow to stage final archives, test them on native desktops and publish those same bytes only after every check succeeds. Apply this dependency to new release and package replacement workflows as well.

Read [GUI_STANDARD.md](GUI_STANDARD.md) and its pinned common standard before editing.

## Package contents

Apply section “Paketinhalt und Bereinigung” of the pinned shared standard to every test build, update and release. Run the package checks on staging and on the finished archive. Review each new dependency, model and path with its consumer. Keep development tools, comparisons and backups outside the delivery. Do not refresh the allowlist automatically, remove user data or infer permission to publish from passing tests.
