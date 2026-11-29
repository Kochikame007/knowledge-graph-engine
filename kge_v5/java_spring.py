"""Compatibility alias for :mod:`kge_v5.acquisition.java_spring`."""

import sys

from kge_v5.acquisition import java_spring as _implementation

sys.modules[__name__] = _implementation
