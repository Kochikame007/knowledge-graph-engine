"""Compatibility alias for :mod:`kge_v5.acquisition.openapi_declarations`."""

import sys

from kge_v5.acquisition import openapi_declarations as _implementation

sys.modules[__name__] = _implementation
