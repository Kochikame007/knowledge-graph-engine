"""Compatibility alias for :mod:`kge_v5.proof.go_grpc_proof`."""

import sys

from kge_v5.proof import go_grpc_proof as _implementation

sys.modules[__name__] = _implementation
