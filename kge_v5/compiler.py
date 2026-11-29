"""Compatibility alias for :mod:`kge_v5.graph.compiler`."""

import sys

from kge_v5.graph import compiler as _implementation

sys.modules[__name__] = _implementation
