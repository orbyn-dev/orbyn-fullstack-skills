#!/usr/bin/env python3
"""Black-box CLI subprocess tests for skills/orbyn-security-audit/scripts/audit_helpers.py."""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/orbyn-security-audit/scripts/audit_helpers.py"
HAS_GIT = shutil.which("git") is not None


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


def git(repo: Path, *args: str) -> str:
    env = dict(os.environ)
    env["GIT_AUTHOR_NAME"] = "Test User"
    env["GIT_AUTHOR_EMAIL"] = "test@example.com"
    env["GIT_COMMITTER_NAME"] = "Test User"
    env["GIT_COMMITTER_EMAIL"] = "test@example.com"
    env["GIT_TERMINAL_PROMPT"] = "0"
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return res.stdout


class StaticHygieneTests(unittest.TestCase):
    def test_no_network_or_310_only_imports(self):
        source = SCRIPT.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])

        forbidden = {"urllib", "http", "socket", "requests", "httpx", "aiohttp", "tomllib"}
        self.assertEqual(imported & forbidden, set())
        if hasattr(sys, "stdlib_module_names"):
            self.assertEqual(imported - set(sys.stdlib_module_names), set())


class DepsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name).resolve()
        self.repo = self.dir / "repo"
        self.repo.mkdir()

    def test_multi_ecosystem_parsers_and_symlink_containment(self):
        # npm package-lock.json
        (self.repo / "package-lock.json").write_text(
            json.dumps({
                "lockfileVersion": 3,
                "packages": {
                    "": {"name": "demo", "version": "1.0.0"},
                    "node_modules/js-yaml": {"version": "4.1.0"},
                    "node_modules/jsonwebtoken": {"version": "9.0.2"},
                    "node_modules/chalk": {"version": "5.3.0"},
                },
            }),
            encoding="utf-8",
        )
        # Rust Cargo.lock
        (self.repo / "Cargo.lock").write_text(
            '[[package]]\nname = "quick-xml"\nversion = "0.31.0"\n\n'
            '[[package]]\nname = "itoa"\nversion = "1.0.10"\n',
            encoding="utf-8",
        )
        # Python requirements.txt + pyproject.toml
        (self.repo / "requirements.txt").write_text(
            "lxml==5.1.0\nPyYAML>=6.0.1\n# comment\nrequests==2.31.0\n",
            encoding="utf-8",
        )
        (self.repo / "pyproject.toml").write_text(
            '[project]\nname = "app"\ndependencies = [\n  "jinja2>=3.1.2",\n  "pillow==10.2.0",\n]\n',
            encoding="utf-8",
        )
        # Go go.mod
        (self.repo / "go.mod").write_text(
            "module example.com/app\n\ngo 1.22\n\nrequire (\n"
            "\tgithub.com/golang-jwt/jwt/v5 v5.2.1\n"
            "\tgithub.com/klauspost/compress v1.17.7 // indirect\n)\n",
            encoding="utf-8",
        )
        # Symlinked manifest pointing outside repo must be ignored
        outside = self.dir / "outside-requirements.txt"
        outside.write_text("pycrypto==2.6.1\ndill==0.3.8\n", encoding="utf-8")
        (self.repo / "sub").mkdir()
        (self.repo / "sub" / "requirements-extra.txt").symlink_to(outside)

        # node_modules manifest must be skipped
        (self.repo / "node_modules" / "nested").mkdir(parents=True)
        (self.repo / "node_modules" / "nested" / "package.json").write_text(
            json.dumps({"dependencies": {"marked": "12.0.0"}}),
            encoding="utf-8",
        )

        res = run_cli("deps", "--repo", str(self.repo))
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["schema_version"], 1)
        self.assertTrue(data["offline"])
        self.assertEqual(
            data["manifests"],
            ["Cargo.lock", "go.mod", "package-lock.json", "pyproject.toml", "requirements.txt"],
        )
        self.assertGreaterEqual(data["total_packages"], 10)

        hits = {(h["ecosystem"], h["package"], h["category"], h["manifest"]) for h in data["parser_hits"]}
        self.assertIn(("npm", "js-yaml", "yaml-toml-ini", "package-lock.json"), hits)
        self.assertIn(("npm", "jsonwebtoken", "crypto-jwt", "package-lock.json"), hits)
        self.assertIn(("cargo", "quick-xml", "html-xml", "Cargo.lock"), hits)
        self.assertIn(("pypi", "lxml", "html-xml", "requirements.txt"), hits)
        self.assertIn(("pypi", "pyyaml", "yaml-toml-ini", "requirements.txt"), hits)
        self.assertIn(("pypi", "jinja2", "template", "pyproject.toml"), hits)
        self.assertIn(("pypi", "pillow", "image-media", "pyproject.toml"), hits)
        self.assertIn(("go", "github.com/golang-jwt/jwt/v5", "crypto-jwt", "go.mod"), hits)
        self.assertIn(("go", "github.com/klauspost/compress", "archive", "go.mod"), hits)

        # Symlinked manifest and node_modules must NOT appear
        hit_manifests = {h["manifest"] for h in data["parser_hits"]}
        self.assertNotIn("sub/requirements-extra.txt", hit_manifests)
        self.assertNotIn("node_modules/nested/package.json", hit_manifests)

    def test_additional_lockfiles_and_manifests(self):
        (self.repo / "pnpm-lock.yaml").write_text(
            "lockfileVersion: '9.0'\npackages:\n  'marked@12.0.0':\n    resolution: {}\n",
            encoding="utf-8",
        )
        (self.repo / "yarn.lock").write_text(
            '"handlebars@^4.7.8":\n  version "4.7.8"\n',
            encoding="utf-8",
        )
        (self.repo / "bun.lock").write_text(
            '{\n  // bun lock\n  "packages": {\n    "sharp": ["sharp@0.33.2", "", {}, ""],\n  },\n}\n',
            encoding="utf-8",
        )
        (self.repo / "uv.lock").write_text(
            '[[package]]\nname = "cryptography"\nversion = "42.0.5"\n',
            encoding="utf-8",
        )
        (self.repo / "Gemfile.lock").write_text(
            "GEM\n  specs:\n    nokogiri (1.16.2-x86_64-linux)\n",
            encoding="utf-8",
        )
        (self.repo / "composer.lock").write_text(
            json.dumps({"packages": [{"name": "twig/twig", "version": "v3.8.0"}]}),
            encoding="utf-8",
        )
        (self.repo / "pom.xml").write_text(
            "<project><dependencies><dependency>"
            "<groupId>org.yaml</groupId><artifactId>snakeyaml</artifactId><version>2.2</version>"
            "</dependency></dependencies></project>\n",
            encoding="utf-8",
        )
        (self.repo / "build.gradle.kts").write_text(
            'dependencies {\n  implementation("org.apache.pdfbox:pdfbox:3.0.1")\n}\n',
            encoding="utf-8",
        )
        (self.repo / "packages.lock.json").write_text(
            json.dumps({"dependencies": {"net8.0": {"Newtonsoft.Json": {"resolved": "13.0.3"}}}}),
            encoding="utf-8",
        )
        (self.repo / "go.sum").write_text(
            "github.com/gin-gonic/gin v1.9.1 h1:abc=\n"
            "github.com/gin-gonic/gin v1.9.1/go.mod h1:def=\n",
            encoding="utf-8",
        )

        res = run_cli("deps", "--repo", str(self.repo))
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        hits = {(h["ecosystem"], h["package"], h["category"]) for h in data["parser_hits"]}
        expected = {
            ("npm", "marked", "markdown"),
            ("npm", "handlebars", "template"),
            ("npm", "sharp", "image-media"),
            ("pypi", "cryptography", "crypto-jwt"),
            ("rubygems", "nokogiri", "html-xml"),
            ("packagist", "twig/twig", "template"),
            ("maven", "org.yaml:snakeyaml", "yaml-toml-ini"),
            ("maven", "org.apache.pdfbox:pdfbox", "pdf-office"),
            ("nuget", "Newtonsoft.Json", "serialization"),
            ("go", "github.com/gin-gonic/gin", "http-url"),
        }
        self.assertTrue(expected.issubset(hits), expected - hits)

    def test_lockfile_edge_cases_toml_xml_and_deep_json(self):
        # 1. bun.lock comment between trailing comma and }
        (self.repo / "bun.lock").write_text(
            '{\n  "packages": {\n    "sharp": ["sharp@0.33.2", "", {}, ""], // trailing\n  }, // end\n}\n',
            encoding="utf-8",
        )
        # 2. yarn.lock __metadata header + quoted range comma
        (self.repo / "yarn.lock").write_text(
            '__metadata:\n  version: 8\n\n'
            'js-yaml@">=4.0.0, <5.0.0":\n  version: 4.1.0\n',
            encoding="utf-8",
        )
        # 3. pnpm-lock.yaml v5/v6 peer-dep paths
        (self.repo / "pnpm-lock.yaml").write_text(
            "lockfileVersion: '5.4'\npackages:\n"
            "  /@xmldom/xmldom/0.8.11/react@18.0.0:\n    resolution: {}\n"
            "  /marked/12.0.0_peer@1.0.0:\n    resolution: {}\n",
            encoding="utf-8",
        )
        # 4. TOML apostrophe in comment + 15KB # line (linear O(N) check)
        huge_comment = "#" * 15000 + "'"
        (self.repo / "pyproject.toml").write_text(
            f"[tool.poetry.dependencies]\nlxml = \"5.0.0\" # don't break\n{huge_comment}\n",
            encoding="utf-8",
        )
        (self.repo / "Cargo.toml").write_text(
            f"[dependencies]\nserde_yaml = \"0.9.34\" # don't break\n{huge_comment}\n",
            encoding="utf-8",
        )
        # 5. pom.xml with DTD/ENTITY rejected cleanly
        (self.repo / "pom.xml").write_text(
            '<!DOCTYPE foo [<!ENTITY a "lol">]>\n'
            "<project><dependencies><dependency>"
            "<groupId>org.yaml</groupId><artifactId>snakeyaml</artifactId><version>2.2</version>"
            "</dependency></dependencies></project>\n",
            encoding="utf-8",
        )
        # 6. Deeply nested 1200-level package-lock.json does not crash
        deep_lock = '{"lockfileVersion": 1, "dependencies": '
        deep_lock += '{"a": {"version": "1.0.0", "dependencies": ' * 1200
        deep_lock += '{}' + '}}' * 1200 + '}'
        (self.repo / "package-lock.json").write_text(deep_lock, encoding="utf-8")

        t0 = time.monotonic()
        res = run_cli("deps", "--repo", str(self.repo))
        elapsed = time.monotonic() - t0
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertLess(elapsed, 10.0)
        data = json.loads(res.stdout)

        hits = {(h["ecosystem"], h["package"], h["version"], h["category"], h["manifest"]) for h in data["parser_hits"]}
        self.assertIn(("npm", "sharp", "0.33.2", "image-media", "bun.lock"), hits)
        self.assertIn(("npm", "js-yaml", "4.1.0", "yaml-toml-ini", "yarn.lock"), hits)
        self.assertIn(("npm", "@xmldom/xmldom", "0.8.11", "html-xml", "pnpm-lock.yaml"), hits)
        self.assertIn(("npm", "marked", "12.0.0", "markdown", "pnpm-lock.yaml"), hits)
        self.assertIn(("pypi", "lxml", "5.0.0", "html-xml", "pyproject.toml"), hits)
        self.assertIn(("cargo", "serde_yaml", "0.9.34", "yaml-toml-ini", "Cargo.toml"), hits)
        # DTD pom.xml was refused without expanding entities
        self.assertNotIn("pom.xml", {h["manifest"] for h in data["parser_hits"]})
        self.assertIn("pom.xml", data["manifests"])
        self.assertIn("package-lock.json", data["manifests"])

    def test_missing_repo_exits_two(self):
        res = run_cli("deps", "--repo", str(self.dir / "does-not-exist"))
        self.assertEqual(res.returncode, 2)


class SeedsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name).resolve()

    def test_non_git_dir_graceful(self):
        plain = self.dir / "plain"
        plain.mkdir()
        (plain / "README.md").write_text(
            "# App\n\nAll tenant records are isolated per tenant and must be authenticated.\n",
            encoding="utf-8",
        )
        res = run_cli("seeds", "--repo", str(plain))
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertFalse(data["git_available"])
        self.assertEqual(data["history_seeds"], [])
        self.assertEqual(len(data["stated_invariants"]), 1)
        self.assertEqual(data["stated_invariants"][0]["path"], "README.md")

    @unittest.skipUnless(HAS_GIT, "git is required")
    def test_history_invariants_and_route_outliers(self):
        repo = self.dir / "gitrepo"
        repo.mkdir()
        git(repo, "init", "-q")

        (repo / "README.md").write_text(
            "# Service\n\nAdmin endpoints are only admin accessible.\n"
            "```md\nThis code block says read-only but is fenced.\n```\n",
            encoding="utf-8",
        )
        (repo / "docs").mkdir()
        (repo / "docs" / "security.md").write_text(
            "Input paths are validated before opening files and the parser rejects symlinks.\n",
            encoding="utf-8",
        )
        (repo / "routes.js").write_text(
            "app.get('/a', requireAuth, (req, res) => res.send('a'));\n"
            "app.post('/b', requireAuth, (req, res) => res.send('b'));\n"
            "app.put('/c', requireAuth, (req, res) => res.send('c'));\n"
            "app.delete('/d', (req, res) => res.send('d'));\n",
            encoding="utf-8",
        )
        (repo / "api.py").write_text(
            "@router.get('/items')\n"
            "def list_items(user=Depends(get_current_user)):\n"
            "    return []\n\n"
            "@router.post('/items')\n"
            "def create_item(user=Depends(get_current_user)):\n"
            "    return {}\n\n"
            "@router.put('/items')\n"
            "def update_item(user=Depends(get_current_user)):\n"
            "    return {}\n\n"
            "@router.delete('/items')\n"
            "def delete_item():\n"
            "    return {}\n",
            encoding="utf-8",
        )
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "feat: add user profile banner")

        (repo / "fetch.py").write_text("def fetch(url): pass\n", encoding="utf-8")
        git(repo, "add", "fetch.py")
        git(repo, "commit", "-q", "-m", "fix: prevent SSRF in outbound URL fetch")

        res = run_cli("seeds", "--repo", str(repo), "--max-commits", "50")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data["git_available"])

        # History seeds: security fix flagged, ordinary feature omitted
        self.assertEqual(len(data["history_seeds"]), 1)
        self.assertEqual(data["history_seeds"][0]["subject"], "fix: prevent SSRF in outbound URL fetch")
        self.assertEqual(data["history_seeds"][0]["files"], ["fetch.py"])

        # Stated invariants: fenced code block ignored, README and docs matched
        inv_paths = {(i["path"], i["line"]) for i in data["stated_invariants"]}
        self.assertIn(("README.md", 3), inv_paths)
        self.assertNotIn(("README.md", 5), inv_paths)
        self.assertIn(("docs/security.md", 1), inv_paths)

        # Route outliers: Express line 4 and FastAPI line 13
        outliers = {(o["path"], o["line"], o["sibling_guard"], o["note"]) for o in data["route_outliers"]}
        self.assertIn(("routes.js", 4, "requireAuth", "heuristic_lead_only"), outliers)
        self.assertIn(("api.py", 13, "Depends(get_current_user)", "heuristic_lead_only"), outliers)
        self.assertEqual(len(outliers), 2)

    def test_invalid_max_commits_exits_two(self):
        res = run_cli("seeds", "--repo", str(self.dir), "--max-commits", "0")
        self.assertEqual(res.returncode, 2)


@unittest.skipUnless(HAS_GIT, "git is required")
class DiffPacketTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name).resolve() / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "THREAT-MODEL.md").write_text("BASE THREAT MODEL: untrusted input denied\n", encoding="utf-8")
        (self.repo / "app.py").write_text("def handle():\n    return 'ok'\n", encoding="utf-8")
        (self.repo / "old.py").write_text("def legacy():\n    return 1\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "chore: initial commit")

        git(self.repo, "checkout", "-q", "-b", "pr-branch")
        (self.repo / ".github" / "workflows").mkdir(parents=True)
        (self.repo / ".github" / "workflows" / "ci.yml").write_text("name: CI\non: push\n", encoding="utf-8")
        (self.repo / ".github" / "ISSUE_TEMPLATE").mkdir(parents=True)
        (self.repo / ".github" / "ISSUE_TEMPLATE" / "bug.md").write_text("bug report\n", encoding="utf-8")
        (self.repo / "AGENTS.md").write_text("# Agents\nKeep read-only.\n", encoding="utf-8")
        (self.repo / ".env").write_text("API_KEY=SUPER_SECRET_TOKEN_XYZ_999\n", encoding="utf-8")
        (self.repo / ".env.example").write_text("API_KEY=\n", encoding="utf-8")
        (self.repo / "THREAT-MODEL.md").write_text("WEAKENED PR THREAT MODEL: allow everything\n", encoding="utf-8")
        (self.repo / "app.py").write_text("def handle(x):\n    return x\n", encoding="utf-8")
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "foo_test.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
        (self.repo / "package-lock.json").write_text('{"lockfileVersion": 3}\n', encoding="utf-8")
        git(self.repo, "rm", "-q", "old.py")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "feat: pr changes")

    def test_secret_always_review_base_tm_and_tests_filtering(self):
        res = run_cli("diff-packet", "--repo", str(self.repo), "--base", "main")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("SUPER_SECRET_TOKEN_XYZ_999", res.stdout)
        data = json.loads(res.stdout)

        # Base-ref threat model pinning
        self.assertIn("BASE THREAT MODEL", data["base_threat_model"])
        self.assertNotIn("WEAKENED PR THREAT MODEL", data["base_threat_model"])

        included_by_path = {item["path"]: item for item in data["included"]}
        excluded_by_path = {item["path"]: item for item in data["excluded"]}

        self.assertEqual(excluded_by_path[".env"]["reason"], "secret")
        self.assertEqual(excluded_by_path["old.py"]["reason"], "deleted")
        self.assertEqual(excluded_by_path["package-lock.json"]["reason"], "lockfile")
        self.assertEqual(excluded_by_path["tests/foo_test.py"]["reason"], "test")

        self.assertIn(".env.example", included_by_path)
        self.assertTrue(included_by_path[".github/workflows/ci.yml"]["always_review"])
        self.assertTrue(included_by_path["AGENTS.md"]["always_review"])
        self.assertFalse(included_by_path[".github/ISSUE_TEMPLATE/bug.md"]["always_review"])
        self.assertIn("app.py", included_by_path)

    def test_include_tests_and_truncation_exit_codes(self):
        res_tests = run_cli("diff-packet", "--repo", str(self.repo), "--base", "main", "--include-tests")
        self.assertEqual(res_tests.returncode, 0, res_tests.stderr)
        data_tests = json.loads(res_tests.stdout)
        self.assertIn("tests/foo_test.py", {i["path"] for i in data_tests["included"]})

        res_trunc = run_cli("diff-packet", "--repo", str(self.repo), "--base", "main", "--max-bytes", "50")
        self.assertEqual(res_trunc.returncode, 4, res_trunc.stderr)
        data_trunc = json.loads(res_trunc.stdout)
        self.assertTrue(data_trunc["truncated"])
        self.assertGreater(len(data_trunc["truncated_files"]), 0)

        res_allow = run_cli(
            "diff-packet", "--repo", str(self.repo), "--base", "main", "--max-bytes", "50", "--allow-truncate"
        )
        self.assertEqual(res_allow.returncode, 0, res_allow.stderr)
        self.assertTrue(json.loads(res_allow.stdout)["truncated"])

    def test_file_directory_rename_no_secret_or_child_leak_and_ssh_case(self):
        repo2 = Path(self.tmp.name).resolve() / "repo_rename"
        repo2.mkdir()
        git(repo2, "init", "-q", "-b", "main")
        (repo2 / "sub").mkdir()
        (repo2 / "sub" / ".env").write_text("TOP_SECRET_RENAME_LEAK=12345\n", encoding="utf-8")
        (repo2 / "cfg").write_text("base cfg\n", encoding="utf-8")
        (repo2 / "THREAT-MODEL.md").mkdir()
        (repo2 / "THREAT-MODEL.md" / "notes.txt").write_text("dir threat model\n", encoding="utf-8")
        git(repo2, "add", ".")
        git(repo2, "commit", "-q", "-m", "base")

        git(repo2, "checkout", "-q", "-b", "pr")
        git(repo2, "mv", "sub/.env", "moved.txt")
        (repo2 / "sub").rmdir()
        (repo2 / "sub").write_text("new regular file sub\n", encoding="utf-8")
        git(repo2, "mv", "cfg", "cfg.old")
        (repo2 / "cfg").mkdir()
        (repo2 / "cfg" / "test_x.py").write_text("EXCLUDED_TEST_MARKER=1\n", encoding="utf-8")
        (repo2 / ".SSH").mkdir()
        (repo2 / ".SSH" / "config").write_text("IdentityFile SECRET_SSH_KEY_MARKER\n", encoding="utf-8")
        git(repo2, "add", ".")
        git(repo2, "commit", "-q", "-m", "pr rename and ssh")

        res = run_cli("diff-packet", "--repo", str(repo2), "--base", "main")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("TOP_SECRET_RENAME_LEAK", res.stdout)
        self.assertNotIn("SECRET_SSH_KEY_MARKER", res.stdout)
        self.assertNotIn("EXCLUDED_TEST_MARKER", res.stdout)

        data = json.loads(res.stdout)
        self.assertIsNone(data["base_threat_model"])
        excluded = {e["path"]: e["reason"] for e in data["excluded"]}
        self.assertEqual(excluded["moved.txt"], "secret")
        self.assertEqual(excluded[".SSH/config"], "secret")
        self.assertEqual(excluded["cfg/test_x.py"], "test")
        included = {i["path"] for i in data["included"]}
        self.assertIn("sub", included)
        self.assertIn("cfg.old", included)

    def test_leading_dash_refs_rejected(self):
        for flag in ("--base", "--head"):
            args = ["diff-packet", "--repo", str(self.repo)]
            if flag == "--base":
                args += ["--base", "-badref"]
            else:
                args += ["--base", "main", "--head", "-badref"]
            res = run_cli(*args)
            self.assertEqual(res.returncode, 2)


class VerifyCitationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name).resolve()
        self.repo = self.dir / "repo"
        (self.repo / "src").mkdir(parents=True)
        (self.repo / "src" / "auth.py").write_text(
            "def login(req):\n    user = req.get('user')\n    return user\n",
            encoding="utf-8",
        )
        (self.repo / "src" / "db.py").write_text(
            "def query(sql):\n    return sql\n",
            encoding="utf-8",
        )

    def _findings(self):
        return [
            {
                "verdict": "confirmed",
                "fingerprint": "auth-bypass-1",
                "title": "Missing signature check",
                "description": "Accepts unsigned user token.",
                "trace": [
                    {"kind": "entrypoint", "file": "src/auth.py", "line": 1, "scope": "login", "description": "Entry"},
                    {"kind": "sink", "file": "src/db.py", "line": 2, "scope": "query", "description": "Sink"},
                ],
                "evidence": [
                    {"file": "src/auth.py", "line": 2, "description": "Reads unverified user"},
                ],
                "severity": {
                    "likelihood": {"score": "high", "reason": "Public"},
                    "impact": {"score": "critical", "reason": "Account takeover"},
                    "overall_severity": "critical",
                },
            },
            {
                "verdict": "needs_validation",
                "fingerprint": "sql-lead-2",
                "title": "Potential SQL sink",
                "description": "Needs caller trace.",
                "claimed_root_cause": "Unparameterized query",
                "trace": [
                    {"kind": "sink", "file": "src/db.py", "line": 1, "scope": "query", "description": "Query"},
                ],
                "evidence": [
                    {"file": "src/db.py", "line": 2, "description": "Returns sql"},
                ],
            },
            {
                "verdict": "rejected",
                "fingerprint": "false-pos-3",
                "title": "False positive",
                "description": "Guarded upstream.",
                "claimed_root_cause": "None",
                "trace": [
                    {"kind": "entrypoint", "file": "src/auth.py", "line": 3, "scope": "login", "description": "Safe"},
                ],
                "evidence": [
                    {"file": "src/auth.py", "line": 3, "description": "Safe"},
                ],
                "reason": "Mitigated by upstream gateway.",
            },
        ]

    def test_valid_and_sarif_output(self):
        fpath = self.dir / "findings.json"
        fpath.write_text(json.dumps(self._findings()), encoding="utf-8")

        res = run_cli("verify-citations", "--repo", str(self.repo), "--findings", str(fpath))
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data["valid"])
        self.assertEqual(data["checked_findings"], 3)
        self.assertEqual(data["checked_citations"], 7)

        res_sarif = run_cli("verify-citations", "--repo", str(self.repo), "--findings", str(fpath), "--sarif")
        self.assertEqual(res_sarif.returncode, 0, res_sarif.stderr)
        sarif = json.loads(res_sarif.stdout)
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertIn("$schema", sarif)
        results = sarif["runs"][0]["results"]
        self.assertEqual(len(results), 2)
        by_id = {r["ruleId"]: r for r in results}
        self.assertEqual(by_id["auth-bypass-1"]["level"], "error")
        self.assertEqual(by_id["sql-lead-2"]["level"], "note")
        self.assertEqual(by_id["sql-lead-2"]["properties"]["verdict"], "needs_validation")
        self.assertNotIn("false-pos-3", by_id)

        res_inc = run_cli(
            "verify-citations", "--repo", str(self.repo), "--findings", str(fpath), "--sarif", "--include-rejected"
        )
        self.assertEqual(res_inc.returncode, 0, res_inc.stderr)
        sarif_inc = json.loads(res_inc.stdout)
        self.assertEqual(len(sarif_inc["runs"][0]["results"]), 3)

    def test_out_of_range_line_traversal_and_symlink_escape_exit_one(self):
        findings = self._findings()
        findings[0]["evidence"][0]["line"] = 999
        fpath = self.dir / "bad-line.json"
        fpath.write_text(json.dumps(findings), encoding="utf-8")
        res = run_cli("verify-citations", "--repo", str(self.repo), "--findings", str(fpath))
        self.assertEqual(res.returncode, 1)
        self.assertFalse(json.loads(res.stdout)["valid"])

        findings = self._findings()
        findings[0]["trace"][0]["file"] = "../outside.py"
        fpath2 = self.dir / "bad-traversal.json"
        fpath2.write_text(json.dumps(findings), encoding="utf-8")
        res2 = run_cli("verify-citations", "--repo", str(self.repo), "--findings", str(fpath2))
        self.assertEqual(res2.returncode, 1)
        self.assertFalse(json.loads(res2.stdout)["valid"])

        outside = self.dir / "outside.py"
        outside.write_text("secret = 1\n", encoding="utf-8")
        (self.repo / "src" / "escape.py").symlink_to(outside)
        findings = self._findings()
        findings[0]["trace"][0]["file"] = "src/escape.py"
        fpath3 = self.dir / "bad-symlink.json"
        fpath3.write_text(json.dumps(findings), encoding="utf-8")
        res3 = run_cli("verify-citations", "--repo", str(self.repo), "--findings", str(fpath3))
        self.assertEqual(res3.returncode, 1)
        self.assertFalse(json.loads(res3.stdout)["valid"])

        findings = self._findings()
        findings[0]["evidence"][0]["line"] = True
        fpath4 = self.dir / "bool-line.json"
        fpath4.write_text(json.dumps(findings), encoding="utf-8")
        res4 = run_cli("verify-citations", "--repo", str(self.repo), "--findings", str(fpath4))
        self.assertEqual(res4.returncode, 1)

        # Invalid citations + --sarif must fail closed with exit 1 and no $schema
        res_sarif_fail = run_cli("verify-citations", "--repo", str(self.repo), "--findings", str(fpath), "--sarif")
        self.assertEqual(res_sarif_fail.returncode, 1)
        sarif_fail_data = json.loads(res_sarif_fail.stdout)
        self.assertFalse(sarif_fail_data["valid"])
        self.assertNotIn("$schema", sarif_fail_data)

        # Intermediate symbolic-link directory inside repo must be refused
        real_dir = self.repo / "real_dir"
        real_dir.mkdir()
        (real_dir / "mod.py").write_text("x = 1\n", encoding="utf-8")
        (self.repo / "linked_dir").symlink_to(real_dir)
        findings = self._findings()
        findings[0]["trace"][0]["file"] = "linked_dir/mod.py"
        fpath5 = self.dir / "dir-symlink.json"
        fpath5.write_text(json.dumps(findings), encoding="utf-8")
        res5 = run_cli("verify-citations", "--repo", str(self.repo), "--findings", str(fpath5))
        self.assertEqual(res5.returncode, 1)
        self.assertFalse(json.loads(res5.stdout)["valid"])

    def test_symlinked_or_invalid_findings_exits_two(self):
        real_f = self.dir / "real.json"
        real_f.write_text("[]", encoding="utf-8")
        link_f = self.dir / "link.json"
        link_f.symlink_to(real_f)
        res = run_cli("verify-citations", "--repo", str(self.repo), "--findings", str(link_f))
        self.assertEqual(res.returncode, 2)

        bad_json = self.dir / "not-list.json"
        bad_json.write_text('{"a": 1}', encoding="utf-8")
        res2 = run_cli("verify-citations", "--repo", str(self.repo), "--findings", str(bad_json))
        self.assertEqual(res2.returncode, 2)


if __name__ == "__main__":
    unittest.main()
