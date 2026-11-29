"""Compatibility alias for :mod:`kge_v5.benchmarks.benchmark`."""

import sys

from kge_v5.benchmarks import benchmark as _implementation

sys.modules[__name__] = _implementation
