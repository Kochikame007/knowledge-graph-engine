"""Compatibility alias for :mod:`kge_v5.acquisition.correlation`."""

import sys

from kge_v5.acquisition import correlation as _implementation

sys.modules[__name__] = _implementation
