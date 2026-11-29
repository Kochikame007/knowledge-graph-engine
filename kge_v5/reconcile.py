"""Compatibility alias for :mod:`kge_v5.graph.reconcile`."""

import sys

from kge_v5.graph import reconcile as _implementation

sys.modules[__name__] = _implementation
