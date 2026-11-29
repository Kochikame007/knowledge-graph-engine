"""Compatibility alias for :mod:`kge_v5.sources.evidence`."""

import sys

from kge_v5.sources import evidence as _implementation

sys.modules[__name__] = _implementation
