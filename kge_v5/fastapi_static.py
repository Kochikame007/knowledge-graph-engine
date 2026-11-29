"""Compatibility alias for :mod:`kge_v5.acquisition.fastapi_static`."""

import sys

from kge_v5.acquisition import fastapi_static as _implementation

sys.modules[__name__] = _implementation
