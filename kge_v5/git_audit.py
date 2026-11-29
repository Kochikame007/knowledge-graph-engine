"""Compatibility alias for :mod:`kge_v5.graph.git_audit`."""

import sys

from kge_v5.graph import git_audit as _implementation

sys.modules[__name__] = _implementation
