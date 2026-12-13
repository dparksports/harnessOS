"""The wheel ships every module in src/ — derived at build time.

The old pyproject.toml listed `py-modules` by hand and the list drifted:
a freshly pip-installed `harness` crashed on first use because shipped
monitor/agent code imports modules (attenuate, fencing, modes, devices,
replay, ...) that the list forgot. Deriving the list from the directory
means a new module is picked up automatically; test_review_packaging.py
asserts the built archive really contains every src/*.py, so a silent
gap can never pass CI again.

Everything else ([project] metadata, entry points, package-dir) stays in
pyproject.toml; setuptools merges the two sources.
"""
import os

from setuptools import setup

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")

# Flat top-level modules only (this project has no package dirs in
# src/); underscore-prefixed files stay private, mirroring the usual
# py-modules convention.
py_modules = sorted(
    name[:-3]
    for name in os.listdir(SRC)
    if name.endswith(".py") and not name.startswith("_")
)

setup(py_modules=py_modules)
