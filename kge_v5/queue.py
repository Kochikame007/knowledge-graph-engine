"""Compatibility alias for :mod:`kge_v5.orchestration.queue`."""

import sys

from kge_v5.orchestration import queue as _implementation

sys.modules[__name__] = _implementation
