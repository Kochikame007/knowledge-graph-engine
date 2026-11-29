"""Compatibility alias for :mod:`kge_v5.acquisition.mechanisms`."""

import sys

from kge_v5.acquisition import mechanisms as _implementation

sys.modules[__name__] = _implementation
