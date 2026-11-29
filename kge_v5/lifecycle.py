"""Compatibility alias for :mod:`kge_v5.orchestration.lifecycle`."""

import sys

from kge_v5.orchestration import lifecycle as _implementation

sys.modules[__name__] = _implementation
