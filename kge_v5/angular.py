"""Compatibility alias for :mod:`kge_v5.acquisition.angular`."""

import sys

from kge_v5.acquisition import angular as _implementation

sys.modules[__name__] = _implementation
