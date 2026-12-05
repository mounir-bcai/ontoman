import importlib

import pytest

import ontoman

CORE_MODULES = [
    "axiom",
    "functional_parse",
    "functional_render",
    "manager",
    "reasoning",
    "renderer",
    "utils",
]


def test_version_is_semver():
    major, minor, patch = ontoman.__version__.split(".")[:3]
    assert all(part.isdigit() for part in (major, minor, patch))


@pytest.mark.parametrize("module", CORE_MODULES)
def test_core_modules_import(module):
    importlib.import_module(f"ontoman.{module}")
