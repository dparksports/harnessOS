# M6-2 — Skill packages

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m6/README.md`. Skills exist as
registry artifacts; this prompt makes them **shippable**: a package format
with a version, a checksum, install/export, and upgrade-as-new-artifact.

## Scope
1. **SPEC v6 addition** — a skill *package* is a registry artifact (kind
   `skill_package`): content `{"skill_name": str, "version": "1.0",
   "checksum": "sha256:<hex of canonical skill content>", "skill": <skill
   content>}`. The checksum binds the package to the exact skill content.
2. **`Registry.install_package(package_content, installer_run_id)`**:
   - verifies the checksum against the embedded skill content (mismatch →
     `ValueError` — a tampered package never installs);
   - publishes the skill content under `skill_name` (dedup applies: identical
     skill already installed → `deduped: True`);
   - records the package artifact itself (kind `skill_package`) with lineage
     `[skill artifact id]`;
   - **upgrade**: same name, new content → new artifact id, new version — the
     registry keeps both; `by_name` resolves to the latest; the old version
     remains addressable by id (immutability).
3. **`Registry.export_package(skill_name) -> package content`** — builds a
   package from the latest installed skill (round-trip: export → install on a
   fresh registry yields the same skill artifact id).
4. **Install is capability-gated at the intent level**: new intent
   `package.install {package: <content>}` — admitted iff
   `allow_install: true`; effector calls `install_package`.

## Contract
Packages bind content by checksum; upgrades never mutate — they append. A
tampered package fails loudly at install, not silently at run time.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) install a valid package → skill usable by name; (2) a package
whose checksum does not match its content raises at install; (3) upgrade with
new content → `by_name` resolves to the new version, the old artifact id
still resolves to the old content; (4) export → install into a fresh registry
→ identical skill artifact id; (5) `package.install` without `allow_install`
denied.

## Guardrails
No signing infrastructure yet (checksums only; signing is future work). No
new dependencies. Update `PROGRESS.md`.
