"""Compatibility alias for the standalone build service."""

import sys

from . import build_service as _implementation

sys.modules[__name__] = _implementation
