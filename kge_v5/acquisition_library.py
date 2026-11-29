"""Compatibility alias for :mod:`kge_v5.acquisition.acquisition_library`."""

import sys

from kge_v5.acquisition import acquisition_library as _implementation

sys.modules[__name__] = _implementation
