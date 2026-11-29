"""Compatibility alias for :mod:`kge_v5.acquisition.build_delivery`."""

import sys

from kge_v5.acquisition import build_delivery as _implementation

sys.modules[__name__] = _implementation
