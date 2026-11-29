"""Compatibility alias for :mod:`kge_v5.acquisition.extraction`."""

import sys

from kge_v5.acquisition import extraction as _implementation

sys.modules[__name__] = _implementation
