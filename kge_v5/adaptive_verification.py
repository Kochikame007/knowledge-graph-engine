"""Compatibility alias for :mod:`kge_v5.proof.adaptive_verification`."""

import sys

from kge_v5.proof import adaptive_verification as _implementation

sys.modules[__name__] = _implementation
