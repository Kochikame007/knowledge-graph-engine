"""Compatibility alias for :mod:`kge_v5.providers.fixture_qualification`."""

import sys

from kge_v5.providers import fixture_qualification as _implementation

sys.modules[__name__] = _implementation
