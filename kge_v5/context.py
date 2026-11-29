"""Compatibility alias for :mod:`kge_v5.graph.context`."""

import sys

from kge_v5.graph import context as _implementation

sys.modules[__name__] = _implementation
