"""Resume an already-managed build from a catalogued legacy source."""

from contextlib import contextmanager
from pathlib import Path

from workspace_import import canonical_path, classify
from workspace_registry import Held, directory_identity, legacy_observations


def require_imported_source(source, finding):
    if finding is None or finding['category'] != 'source':
        raise Held('Select a source worktree recorded in the legacy catalog')
    try:
        identity = directory_identity(source)
        category = classify(source)
    except (OSError, ValueError) as error:
        raise Held('Could not verify the imported source worktree') from error
    if identity != finding['identity']:
        raise Held('Imported source identity changed since the catalog observation')
    if category != 'source':
        raise Held('Imported source classification changed since the catalog observation')


def register_imported_output(catalog, registry, source, output, owner):
    """Enroll the catalog before creating a managed generation for its source."""
    source = canonical_path(source)
    catalog = canonical_path(catalog)
    require_imported_source(source, legacy_observations(catalog).get(str(source)))
    registry.protect_legacy_catalog(catalog)
    return registry.register(output, owner)


@contextmanager
def resume_imported_build(catalog, workspace, toolchain, command, options, expected_files):
    """Use the catalog for source identity and GC-06 for checkpoint and lease validation."""
    catalog = canonical_path(Path(catalog).absolute())
    source = canonical_path(workspace.source)
    finding = legacy_observations(catalog).get(str(source))
    require_imported_source(source, finding)
    workspace.registry.protect_legacy_catalog(catalog)

    with workspace.resume(toolchain, command, options, expected_files) as output:
        require_imported_source(source, finding)
        yield output
