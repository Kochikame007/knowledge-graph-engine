"""Compatibility alias for :mod:`kge_v5.acquisition.observations`."""

import sys

from kge_v5.acquisition import observations as _implementation

sys.modules[__name__] = _implementation
