"""Compatibility alias for :mod:`kge_v5.providers.model_codex`."""

import sys

from kge_v5.providers import model_codex as _implementation

sys.modules[__name__] = _implementation
