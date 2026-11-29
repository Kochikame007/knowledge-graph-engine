"""Compatibility alias for :mod:`kge_v5.graph.explorer`."""

import sys

from kge_v5.graph import explorer as _implementation

sys.modules[__name__] = _implementation
