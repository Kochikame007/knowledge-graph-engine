"""Compatibility alias for :mod:`kge_v5.acquisition.mechanism_catalog`."""

import sys

from kge_v5.acquisition import mechanism_catalog as _implementation

sys.modules[__name__] = _implementation
