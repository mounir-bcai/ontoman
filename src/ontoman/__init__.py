"""Utilities for managing, rendering and querying OWL ontologies on top of owlapy."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("ontoman")
except PackageNotFoundError:  # running from a source tree without installation
    __version__ = "0.0.0"

__all__ = ["__version__"]
