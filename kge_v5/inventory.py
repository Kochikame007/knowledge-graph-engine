"""Compatibility alias for :mod:`kge_v5.sources.inventory`."""

import sys

from kge_v5.sources import inventory as _implementation

sys.modules[__name__] = _implementation
