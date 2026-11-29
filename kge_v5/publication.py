"""Compatibility alias for :mod:`kge_v5.graph.publication`."""

import sys

from kge_v5.graph import publication as _implementation

sys.modules[__name__] = _implementation
