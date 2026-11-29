"""Compatibility alias for :mod:`kge_v5.acquisition.openapi`."""

import sys

from kge_v5.acquisition import openapi as _implementation

sys.modules[__name__] = _implementation
