"""Compatibility alias for :mod:`kge_v5.graph.traces`."""

import sys

from kge_v5.graph import traces as _implementation

sys.modules[__name__] = _implementation
