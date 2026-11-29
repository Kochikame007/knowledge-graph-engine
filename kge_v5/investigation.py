"""Compatibility alias for :mod:`kge_v5.acquisition.investigation`."""

import sys

from kge_v5.acquisition import investigation as _implementation

sys.modules[__name__] = _implementation
