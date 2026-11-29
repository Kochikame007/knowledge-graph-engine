"""Compatibility alias for :mod:`kge_v5.sources.registry`."""

import sys

from kge_v5.sources import registry as _implementation

sys.modules[__name__] = _implementation
