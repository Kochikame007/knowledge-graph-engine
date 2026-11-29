"""Compatibility alias for :mod:`kge_v5.graph.knowledge_layout`."""

import sys

from kge_v5.graph import knowledge_layout as _implementation

sys.modules[__name__] = _implementation
