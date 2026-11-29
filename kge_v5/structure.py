"""Compatibility alias for :mod:`kge_v5.sources.structure`."""

import sys

from kge_v5.sources import structure as _implementation

sys.modules[__name__] = _implementation
