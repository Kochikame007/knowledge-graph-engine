"""Compatibility alias for :mod:`kge_v5.orchestration.runtime`."""

import sys

from kge_v5.orchestration import runtime as _implementation

sys.modules[__name__] = _implementation
