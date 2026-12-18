# Release checklist for 1.4.1rc1

Base commit [c4ffb07](https://github.com/Piyush-Thakur7/autofind/commit/c4ffb07b8e70ab17ce54484340a611d913d767dd). The source bundle is a standalone distribution of the relevant program, integration, documentation and test files. Use the patch in an existing checkout to retain the rest of the repository.

1. Start from a clean branch based on the indicated commit. Check the patch with `git apply --check <patch>` before applying. Review the resulting diff, including the new read-only-permissions CI workflow. Do not overwrite parallel edits.
2. Run `python scripts/verify.py` and `python scripts/benchmark.py`. Compare compact and expanded output. On the new branch, run the supplied CI matrix across Windows, macOS and Linux. The workflow needs permission to add a GitHub Actions file.
3. On Windows test START-WINDOWS.cmd with a space in the path. Test both declining setup and installing. Confirm an unmodified 1.3.0 home upgrades and custom changes are protected. Check default uninstall before testing archive mode on disposable data.
4. Open fresh Antigravity, Claude Code and Codex sessions. Confirm activation, a short audit, details without writes, rejecting or editing a plan, and approved local work. Check that an unlisted push, data export or publish step requires new approval. A standalone test cannot establish these host behaviors.
5. For a realistic analytics task, test with synthetic users only. Confirm guest and unrelated-user reads fail, the intended administrator succeeds, exports require authorization and the server listens only on loopback. Separate local changes from production publishing. Use matching before and after builds, measure cold and warm page loads, and report bundle bytes separately.
6. Before calling the build stable, record test outcomes on real clients. Compare native discovery with autofind on unseen tasks using the same model and fresh sessions. Track actual input, cached input and output tokens, success, verification quality, latency and cost. Do not infer account savings from CLI bytes. Publish only after repository-owner approval.

## Checked here

Linux, Python 3.12.16, synthetic inputs and disposable installation directories. A migration from the reviewed v1.3.0 scripts preserved 59 generated vault files byte for byte through upgrade and default removal. No personal vault or production project was used. The CI configuration and native client checks are pending. No remote release is implied.
