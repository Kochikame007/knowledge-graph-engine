"""Compatibility alias for :mod:`kge_v5.sources.onboarding`."""

import sys

from kge_v5.sources import onboarding as _implementation

sys.modules[__name__] = _implementation
