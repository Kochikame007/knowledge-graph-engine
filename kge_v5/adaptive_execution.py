"""Compatibility alias for :mod:`kge_v5.acquisition.adaptive_execution`."""

import sys

from kge_v5.acquisition import adaptive_execution as _implementation

sys.modules[__name__] = _implementation
