"""Compatibility alias for :mod:`kge_v5.orchestration.freshness`."""

import sys

from kge_v5.orchestration import freshness as _implementation

sys.modules[__name__] = _implementation
