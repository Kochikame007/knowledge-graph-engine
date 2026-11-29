"""Compatibility alias for :mod:`kge_v5.proof.source_witness`."""

import sys

from kge_v5.proof import source_witness as _implementation

sys.modules[__name__] = _implementation
