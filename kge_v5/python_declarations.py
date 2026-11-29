"""Compatibility alias for :mod:`kge_v5.acquisition.python_declarations`."""

import sys

from kge_v5.acquisition import python_declarations as _implementation

sys.modules[__name__] = _implementation
