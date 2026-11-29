"""Compatibility alias for :mod:`kge_v5.graph.query`."""

import sys

from kge_v5.graph import query as _implementation

sys.modules[__name__] = _implementation
