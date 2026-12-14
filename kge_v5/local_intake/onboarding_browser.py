"""Compatibility alias for the local workspace HTTP transport."""

import sys

from kge_v5.entrypoints.http import local_workspace as _implementation

sys.modules[__name__] = _implementation
