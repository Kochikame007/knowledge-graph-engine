"""Compatibility imports for the former standalone Java command owner."""

from kge_v5.entrypoints.cli.repo_graph import load_parser, run
from kge_v5.local.artifacts import require_empty_output as _output_ready
from kge_v5.local.source_identity import repository_identity as _identity
from kge_v5.local_go import source

from . import graph, proof
from .build_service import (
    _category,
    _read,
    _summary,
    build as _build,
    eligible_source as _eligible,
    render_viewer as _render_viewer,
    view as _view,
    viewer_coverage as _viewer_coverage,
)
