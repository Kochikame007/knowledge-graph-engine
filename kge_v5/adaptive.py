"""Compatibility alias for :mod:`kge_v5.acquisition.adaptive`."""

import sys

from kge_v5.acquisition import adaptive as _implementation

sys.modules[__name__] = _implementation
