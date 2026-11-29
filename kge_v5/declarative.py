"""Compatibility alias for :mod:`kge_v5.acquisition.declarative`."""

import sys

from kge_v5.acquisition import declarative as _implementation

sys.modules[__name__] = _implementation
