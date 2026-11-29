"""Compatibility alias for :mod:`kge_v5.graph.engineering`."""

import sys

from kge_v5.graph import engineering as _implementation

sys.modules[__name__] = _implementation
