"""Compatibility alias for :mod:`kge_v5.acquisition.ingestion_plan`."""

import sys

from kge_v5.acquisition import ingestion_plan as _implementation

sys.modules[__name__] = _implementation
