# GridGuard AI project instructions

## Permanent Git workflow

Apply this sequence after every completed phase. Keep the existing history intact.

1. Run focused tests and relevant regression checks with existing dependencies. Verify any frozen inputs affected by the work. Resolve failures before marking the phase complete.
2. Inspect `git status --short --branch`, the working and staged diffs, and the contents of untracked candidates. Preserve unrelated work. Check the live `origin/main` tip and review all outgoing changes, including earlier local commits, for secrets, sensitive information, restricted datasets and oversized files.
3. Update the engineering documentation and [project handoff](reports/project_status_handoff.md) with results, reproduction steps, limitations and approval boundaries.
4. Stage reviewed project files by explicit path. Exclude credentials, authorization keys, environment files, virtual environments, caches, raw data, private case exports and oversized generated artifacts. Check the staged paths, `git diff --cached` and `git diff --cached --check`.
5. After successful verification, create a descriptive phase-specific **local** Git commit.
6. Verify the resulting commit and working tree with `git log -1`, `git show --stat HEAD` and `git status --short --branch`. For a successfully completed and verified phase the user authorizes a routine fast-forward push from local `main` with `git push origin main`.
7. Compare `git rev-parse HEAD`, `git rev-parse origin/main` and `git ls-remote --heads origin refs/heads/main` and recheck the working tree. Report the hash, commit message, push and synchronization status and any remaining uncommitted files. State when the working tree is clean.

Stop and report any security concern or push conflict. Never force-push or rewrite Git history. Respect any requested approval gate before starting another phase.

## Project boundaries

- Preserve frozen ML research assets and operational scoring. Choose regression tests that avoid retraining or replacing archives.
- Keep CEEW observations, simulated evidence and offline SGCC predictions separate. Retain missing values, observed zeros, units and source identity.
- Keep diagnostic artifacts local. Use the existing loopback and research authorization checks for private diagnostic APIs. Never log access keys.
