"""Disposable Git workspaces for GC-01 measurements; never points at a real checkout."""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import os
import subprocess
import tempfile


@dataclass(frozen=True)
class WorkspaceFixture:
    root: Path
    repository: Path
    agents: tuple
    shared_cache: Path
    expected: dict


def git_environment():
    """Ignore caller Git overrides and user/system configuration for synthetic Git."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT='0', GIT_NO_LAZY_FETCH='1')
    return env


def _git(path, *args):
    return subprocess.run(
        ['git', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false',
         '-c', 'core.hooksPath=', '-C', str(path), *args],
        check=True, capture_output=True, text=True, env=git_environment(), timeout=120,
    ).stdout.strip()


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')


@contextmanager
def workspace_fixture(agent_count):
    """Yield isolated paths and expected discovery/resumption facts for 1, 10 or 50 agents.

    Each agent has a registered, dirty feature worktree. The primary repository and
    its Git common directory are shared; the ignored cache belongs to the primary.
    All paths cease to exist when the context exits, including on exceptions.
    """
    if type(agent_count) is not int or agent_count not in (1, 10, 50):
        raise ValueError('agent_count must be 1, 10 or 50')
    with tempfile.TemporaryDirectory(prefix='gc01-') as temporary:
        root = Path(temporary).resolve() / 'library'
        root.mkdir()
        _git(root, 'init', '-q', '-b', 'main')
        _write(root / '.gitignore', 'repo/\noutput/\n')
        _write(root / '.orbyn/harness.json', '{"schema_version":1,"cleanup":{"enabled":true}}')
        _write(root / 'skills/catalog.json', '{"schema_version":1,"skills":{"fixture":{}}}')
        _write(root / 'scripts/sync-agent-models.py', '# synthetic\n')
        _write(root / '.claude/skills/fixture', 'synthetic\n')
        _git(root, 'add', '.')
        _git(root, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'baseline')
        _git(root, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
        repo = root / 'repo' / 'widget'
        repo.mkdir(parents=True)
        _git(repo, 'init', '-q', '-b', 'main')
        _write(repo / '.gitignore', 'target/\n')
        _write(repo / '.orbyn/harness.json', '{"schema_version":1,"cleanup":{"enabled":true}}')
        _write(repo / 'REBUILD.txt', 'synthetic build\n')
        _write(repo / 'source.txt', 'baseline\n')
        _git(repo, 'add', '.')
        _git(repo, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'baseline')
        _git(repo, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
        cache = repo / 'target'
        _write(cache / 'shared.bin', 'shared cache\n')
        agents = []
        pickup_records = {}
        for index in range(agent_count):
            name = f'agent-{index:02d}'
            tree = root / 'repo' / 'widget-wt' / name
            _git(repo, 'worktree', 'add', '-q', '-b', f'feature/{name}', str(tree), 'HEAD')
            _write(tree / 'source.txt', f'unfinished {name}\n')
            handoff = f'Continue feature/{name} in its existing worktree.\n'
            request = f'Finish synthetic task for {name}.\n'
            _write(root / 'output' / name / 'handoff.txt', handoff)
            _write(root / 'output' / name / 'request.txt', request)
            pickup_records[str(tree)] = {'handoff': handoff, 'request': request}
            agents.append(tree)
        yield WorkspaceFixture(root, repo, tuple(agents), cache, {
            'worktree_branches': {str(p): f'feature/{p.name}' for p in agents},
            'protected_worktrees': tuple(agents),
            'shared_cache': cache,
            'pickup_records': pickup_records,
            'resume_content': {str(p): f'unfinished {p.name}\n' for p in agents},
        })
