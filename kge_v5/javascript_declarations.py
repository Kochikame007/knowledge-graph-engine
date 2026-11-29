"""Compatibility alias for :mod:`kge_v5.acquisition.javascript_declarations`."""

import sys

from kge_v5.acquisition import javascript_declarations as _implementation

sys.modules[__name__] = _implementation
