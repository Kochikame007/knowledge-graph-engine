"""Compatibility alias for :mod:`kge_v5.providers.supervised_exchange`."""

import sys

from kge_v5.providers import supervised_exchange as _implementation

sys.modules[__name__] = _implementation
