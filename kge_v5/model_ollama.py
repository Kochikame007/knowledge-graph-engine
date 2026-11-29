"""Compatibility alias for :mod:`kge_v5.providers.model_ollama`."""

import sys

from kge_v5.providers import model_ollama as _implementation

sys.modules[__name__] = _implementation
