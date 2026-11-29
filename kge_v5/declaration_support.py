"""Compatibility alias for :mod:`kge_v5.acquisition.declaration_support`."""

import sys

from kge_v5.acquisition import declaration_support as _implementation

sys.modules[__name__] = _implementation
