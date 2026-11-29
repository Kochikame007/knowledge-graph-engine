"""Compatibility alias for :mod:`kge_v5.graph.ontology`."""

import sys

from kge_v5.graph import ontology as _implementation

sys.modules[__name__] = _implementation
