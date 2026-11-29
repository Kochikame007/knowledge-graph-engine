"""Compatibility alias for :mod:`kge_v5.sources.source`."""

import sys

from kge_v5.sources import source as _implementation

sys.modules[__name__] = _implementation
