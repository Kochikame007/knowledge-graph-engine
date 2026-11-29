"""Compatibility alias for :mod:`kge_v5.proof.verification`."""

import sys

from kge_v5.proof import verification as _implementation

sys.modules[__name__] = _implementation
