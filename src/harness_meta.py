"""M30-0: the single source of truth for the release version.

Every surface — the pyproject metadata, the CLI banner, the docs — reads
the version from here. Nothing else hardcodes it.

The calendar line (v2026.10.5.N, one N per milestone from M40) is the
scheme in use. This stayed at "3.0.0" while the README said
v2026.10.5.12 and the changelog v2026.10.5.1 (review find); it now
carries the latest release, and test_m30_ship holds the three surfaces
to it. The repository's tags already run v2026.10.5.1 through
v2026.10.5.51 — .12 through .50 on four commits no branch contains —
so the code review's fixes take .52, the next number anyone can claim.
"""

__version__ = "2026.10.5.52"
