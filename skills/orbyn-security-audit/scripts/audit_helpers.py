#!/usr/bin/env python3
"""Offline mechanical helpers for local security audits and diff reviews.

Strictly read-only on the target repository, zero network access, and zero
execution of target code or package hooks. Outputs deterministic JSON on stdout.

Subcommands:
  deps              Offline lockfile/manifest inventory & untrusted-parser hits
  seeds             Mechanical history, stated-invariant, and route-outlier leads
  diff-packet       Deterministic range diff packet with secret & base-TM guards
  verify-citations  Mechanical citation verifier & optional SARIF 2.1.0 export
"""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
import xml.etree.ElementTree as ET
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

SCHEMA_VERSION = 1
MAX_MANIFEST_BYTES = 16 * 1024 * 1024
MAX_FINDINGS_BYTES = 16 * 1024 * 1024
MAX_SOURCE_BYTES = 64 * 1024 * 1024
MAX_INVARIANT_BYTES = 1 * 1024 * 1024
MAX_INVARIANT_FILES = 100
MAX_ROUTE_FILE_BYTES = 512 * 1024
MAX_THREAT_MODEL_BYTES = 32 * 1024
MAX_CITATION_ERRORS = 100

EXIT_OK = 0
EXIT_INVALID = 1
EXIT_BAD_INPUT = 2
EXIT_TRUNCATED = 4

SKIP_DIRS = frozenset({
    ".git",
    "node_modules",
    "vendor",
    ".venv",
    "venv",
    "dist",
    "build",
    "target",
    "__pycache__",
    ".next",
    "orbyn-references",
})

# Built-in static catalog of libraries commonly used to parse or process untrusted inputs.
# Structure: category -> ecosystem -> iterable of package names.
PARSER_CATALOG: Dict[str, Dict[str, Tuple[str, ...]]] = {
    "html-xml": {
        "npm": (
            "htmlparser2", "parse5", "cheerio", "jsdom", "linkedom", "node-html-parser",
            "sanitize-html", "dompurify", "isomorphic-dompurify", "xml2js", "fast-xml-parser",
            "@xmldom/xmldom", "xmldom", "sax", "libxmljs", "libxmljs2", "xml-crypto",
            "txml", "xpath", "xml-js",
        ),
        "pypi": (
            "lxml", "beautifulsoup4", "html5lib", "bleach", "nh3", "xmltodict",
            "defusedxml", "python3-saml", "xmlsec",
        ),
        "cargo": ("quick-xml", "xml-rs", "roxmltree", "xmltree", "html5ever", "scraper", "ammonia"),
        "go": (
            "golang.org/x/net", "github.com/PuerkitoBio/goquery",
            "github.com/microcosm-cc/bluemonday", "github.com/beevik/etree",
            "github.com/antchfx/xmlquery", "github.com/russellhaering/goxmldsig",
            "github.com/crewjam/saml",
        ),
        "rubygems": ("nokogiri", "loofah", "sanitize", "rexml", "ox", "ruby-saml"),
        "packagist": ("ezyang/htmlpurifier", "masterminds/html5", "onelogin/php-saml", "sabre/xml"),
        "maven": (
            "org.jsoup:jsoup", "org.owasp.antisamy:antisamy", "org.dom4j:dom4j",
            "xerces:xercesImpl", "com.fasterxml.jackson.dataformat:jackson-dataformat-xml",
            "org.opensaml:opensaml-core",
        ),
        "nuget": ("HtmlAgilityPack", "AngleSharp", "HtmlSanitizer", "System.Security.Cryptography.Xml"),
    },
    "markdown": {
        "npm": ("marked", "markdown-it", "turndown", "remark-parse", "micromark", "showdown"),
        "pypi": ("markdown", "mistune", "markdown-it-py", "commonmark"),
        "cargo": ("pulldown-cmark", "comrak"),
        "go": ("github.com/yuin/goldmark", "github.com/gomarkdown/markdown"),
        "rubygems": ("kramdown", "redcarpet", "commonmarker"),
        "packagist": ("league/commonmark", "erusev/parsedown"),
        "maven": ("org.commonmark:commonmark", "com.vladsch.flexmark:flexmark"),
        "nuget": ("Markdig",),
    },
    "pdf-office": {
        "npm": ("pdfjs-dist", "pdf-parse", "pdf-lib", "mammoth", "xlsx", "exceljs", "docx"),
        "pypi": ("pypdf", "pypdf2", "pdfminer.six", "pymupdf", "openpyxl", "python-docx", "xlrd"),
        "cargo": ("lopdf", "pdf", "calamine"),
        "go": ("github.com/ledongthuc/pdf", "github.com/pdfcpu/pdfcpu", "github.com/xuri/excelize"),
        "rubygems": ("pdf-reader", "roo"),
        "packagist": ("smalot/pdfparser", "phpoffice/phpspreadsheet"),
        "maven": ("org.apache.pdfbox:pdfbox", "org.apache.tika:tika-core", "org.apache.poi:poi"),
        "nuget": ("PdfPig", "itext7", "DocumentFormat.OpenXml"),
    },
    "image-media": {
        "npm": (
            "sharp", "jimp", "image-size", "exifr", "pngjs", "jpeg-js",
            "exif-parser", "probe-image-size", "fluent-ffmpeg",
        ),
        "pypi": ("pillow", "imageio", "wand", "pydub", "opencv-python"),
        "cargo": ("image", "png", "jpeg-decoder", "kamadak-exif"),
        "go": ("golang.org/x/image", "github.com/disintegration/imaging", "github.com/rwcarlsen/goexif"),
        "rubygems": ("mini_magick", "rmagick", "image_processing"),
        "packagist": ("intervention/image",),
        "maven": ("com.twelvemonkeys.imageio:imageio-core", "com.drewnoakes:metadata-extractor"),
        "nuget": ("SixLabors.ImageSharp", "Magick.NET-Q16-AnyCPU"),
    },
    "archive": {
        "npm": (
            "tar", "tar-stream", "tar-fs", "adm-zip", "yauzl", "unzipper",
            "jszip", "decompress", "node-stream-zip", "extract-zip", "fflate", "pako",
        ),
        "pypi": ("py7zr", "rarfile", "zipfile36"),
        "cargo": ("zip", "tar", "flate2", "zstd", "xz2"),
        "go": (
            "github.com/mholt/archiver", "github.com/klauspost/compress",
            "github.com/ulikunitz/xz", "github.com/nwaples/rardecode", "github.com/mholt/archives",
        ),
        "rubygems": ("rubyzip", "minitar"),
        "packagist": ("nelexa/zip",),
        "maven": ("org.apache.commons:commons-compress", "net.lingala.zip4j:zip4j"),
        "nuget": ("SharpZipLib", "SharpCompress"),
    },
    "yaml-toml-ini": {
        "npm": ("js-yaml", "yaml", "toml", "@iarna/toml", "smol-toml", "ini", "dotenv", "json5", "hjson", "jsonc-parser"),
        "pypi": ("pyyaml", "ruamel.yaml", "toml", "tomli", "tomli-w", "tomlkit", "configobj", "json5"),
        "cargo": ("serde_yaml", "yaml-rust", "yaml-rust2", "toml", "json5", "rust-ini"),
        "go": (
            "gopkg.in/yaml.v2", "gopkg.in/yaml.v3", "sigs.k8s.io/yaml",
            "github.com/goccy/go-yaml", "go.yaml.in/yaml",
            "github.com/BurntSushi/toml", "github.com/pelletier/go-toml", "gopkg.in/ini.v1",
        ),
        "rubygems": ("psych", "toml-rb", "inifile"),
        "packagist": ("symfony/yaml",),
        "maven": ("org.yaml:snakeyaml", "com.fasterxml.jackson.dataformat:jackson-dataformat-yaml", "org.ini4j:ini4j"),
        "nuget": ("YamlDotNet", "Tomlyn"),
    },
    "template": {
        "npm": ("handlebars", "ejs", "pug", "nunjucks", "mustache", "eta", "liquidjs", "lodash.template"),
        "pypi": ("jinja2", "mako", "tornado", "chameleon", "chevron"),
        "cargo": ("tera", "handlebars", "askama", "minijinja", "liquid"),
        "go": ("github.com/flosch/pongo2", "github.com/osteele/liquid"),
        "rubygems": ("erb", "liquid", "slim", "haml", "mustache"),
        "packagist": ("twig/twig", "mustache/mustache"),
        "maven": (
            "org.freemarker:freemarker", "org.apache.velocity:velocity-engine-core",
            "org.thymeleaf:thymeleaf", "com.github.jknack:handlebars",
        ),
        "nuget": ("RazorEngine", "Scriban", "Fluid.Core"),
    },
    "sql-orm": {
        "npm": (
            "pg", "mysql", "mysql2", "sqlite3", "better-sqlite3", "mssql",
            "sequelize", "typeorm", "prisma", "@prisma/client", "knex", "drizzle-orm",
        ),
        "pypi": (
            "sqlalchemy", "psycopg2", "psycopg2-binary", "psycopg", "pymysql",
            "mysqlclient", "aiosqlite", "django", "peewee", "tortoise-orm",
        ),
        "cargo": ("sqlx", "diesel", "rusqlite", "sea-orm", "tokio-postgres"),
        "go": (
            "gorm.io/gorm", "github.com/jmoiron/sqlx", "github.com/jackc/pgx",
            "github.com/go-sql-driver/mysql", "github.com/mattn/go-sqlite3",
        ),
        "rubygems": ("activerecord", "sequel", "pg", "mysql2", "sqlite3"),
        "packagist": ("doctrine/dbal", "doctrine/orm", "illuminate/database"),
        "maven": ("org.hibernate.orm:hibernate-core", "org.jooq:jooq", "org.mybatis:mybatis", "org.postgresql:postgresql"),
        "nuget": ("Microsoft.EntityFrameworkCore", "Dapper", "Npgsql", "Microsoft.Data.SqlClient"),
    },
    "crypto-jwt": {
        "npm": ("jsonwebtoken", "jose", "jwt-decode", "node-forge", "crypto-js", "bcrypt", "argon2", "asn1.js"),
        "pypi": ("pyjwt", "python-jose", "cryptography", "pycryptodome", "passlib", "bcrypt", "asn1crypto", "authlib"),
        "cargo": ("jsonwebtoken", "ring", "rustls", "openssl", "argon2", "der", "asn1-rs"),
        "go": (
            "github.com/golang-jwt/jwt", "github.com/go-jose/go-jose",
            "github.com/lestrrat-go/jwx", "golang.org/x/crypto",
        ),
        "rubygems": ("jwt", "bcrypt"),
        "packagist": ("firebase/php-jwt", "lcobucci/jwt"),
        "maven": ("com.nimbusds:nimbus-jose-jwt", "io.jsonwebtoken:jjwt-api", "org.bouncycastle:bcprov-jdk18on"),
        "nuget": ("System.IdentityModel.Tokens.Jwt", "BouncyCastle.Cryptography"),
    },
    "http-url": {
        "npm": (
            "axios", "node-fetch", "got", "undici", "url-parse", "whatwg-url", "qs", "query-string",
            "path-to-regexp", "ipaddr.js", "ip", "tough-cookie", "cookie", "busboy", "formidable",
            "multer", "uri-js",
        ),
        "pypi": (
            "requests", "httpx", "aiohttp", "urllib3", "yarl", "furl",
            "python-multipart", "multipart", "werkzeug", "starlette",
        ),
        "cargo": ("reqwest", "url", "httparse", "http", "hyper", "multer", "cookie"),
        "go": (
            "github.com/gorilla/mux", "github.com/go-chi/chi", "github.com/gin-gonic/gin",
            "github.com/labstack/echo", "github.com/gofiber/fiber", "github.com/valyala/fasthttp",
        ),
        "rubygems": ("faraday", "httparty", "addressable", "rack", "multipart-post"),
        "packagist": ("guzzlehttp/guzzle", "guzzlehttp/psr7", "symfony/http-foundation", "league/uri"),
        "maven": ("org.apache.httpcomponents.client5:httpclient5", "com.squareup.okhttp3:okhttp", "io.netty:netty-codec-http"),
        "nuget": ("RestSharp", "Flurl.Http"),
    },
    "serialization": {
        "npm": (
            "protobufjs", "msgpackr", "@msgpack/msgpack", "cbor", "cbor-x", "bson",
            "avsc", "graphql", "ws", "csv-parse", "papaparse", "fast-csv", "serialize-javascript",
        ),
        "pypi": (
            "msgpack", "protobuf", "cbor2", "graphql-core", "dill", "cloudpickle",
            "jsonpickle", "orjson", "ujson", "pydantic", "marshmallow",
        ),
        "cargo": ("serde_json", "prost", "rmp-serde", "ciborium", "serde_cbor", "bincode", "async-graphql", "tungstenite"),
        "go": (
            "google.golang.org/protobuf", "github.com/golang/protobuf", "github.com/vmihailenco/msgpack",
            "github.com/fxamacker/cbor", "github.com/tidwall/gjson", "github.com/valyala/fastjson",
            "github.com/graph-gophers/graphql-go", "github.com/99designs/gqlgen", "github.com/gorilla/websocket",
        ),
        "rubygems": ("msgpack", "google-protobuf", "graphql", "oj"),
        "packagist": ("webonyx/graphql-php", "jms/serializer"),
        "maven": (
            "com.fasterxml.jackson.core:jackson-databind", "com.google.code.gson:gson",
            "com.google.protobuf:protobuf-java", "com.esotericsoftware:kryo",
        ),
        "nuget": ("Newtonsoft.Json", "Google.Protobuf", "MessagePack", "GraphQL"),
    },
}


class HelperInputError(Exception):
    """Raised when CLI input, target directory, or input file cannot be safely processed."""


def _build_parser_lookup() -> Dict[str, Dict[str, str]]:
    lookup: Dict[str, Dict[str, str]] = {}
    for category, ecosystems in PARSER_CATALOG.items():
        for eco, names in ecosystems.items():
            eco_map = lookup.setdefault(eco, {})
            for pkg in names:
                key = _canon_pkg(eco, pkg)
                eco_map.setdefault(key, category)
    return lookup


def _canon_pkg(ecosystem: str, name: str) -> str:
    low = name.strip().lower()
    if ecosystem == "pypi":
        return re.sub(r"[-_.]+", "-", low)
    return low


PARSER_LOOKUP = _build_parser_lookup()


def _match_parser_category(ecosystem: str, package: str) -> Optional[str]:
    eco_map = PARSER_LOOKUP.get(ecosystem)
    if not eco_map or not package:
        return None
    key = _canon_pkg(ecosystem, package)
    if key in eco_map:
        return eco_map[key]
    if ecosystem == "go":
        for entry, category in eco_map.items():
            if key.startswith(entry + "/"):
                return category
    return None


def _is_contained(root: str, candidate: str) -> bool:
    try:
        return os.path.commonpath([root, candidate]) == root and candidate != root
    except ValueError:
        return False


def _validate_repo_dir(repo_arg: str) -> str:
    if not repo_arg or not os.path.exists(repo_arg) or not os.path.isdir(repo_arg):
        raise HelperInputError(f"repository directory does not exist or is not a directory: {repo_arg!r}")
    repo_root = os.path.realpath(repo_arg)
    if not os.path.isdir(repo_root):
        raise HelperInputError(f"resolved repository path is not a directory: {repo_arg!r}")
    return repo_root


def _read_regular_bytes(path: str, max_bytes: int, label: str = "file") -> bytes:
    """Open a regular non-symbolic-link file without following links and bound its size."""
    if os.path.islink(path):
        raise HelperInputError(f"{label} must not be a symbolic link: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise HelperInputError(f"cannot open {label} safely: {exc}") from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise HelperInputError(f"{label} must be a regular file: {path}")
        if st.st_size > max_bytes:
            raise HelperInputError(f"{label} exceeds {max_bytes} byte limit: {path}")
        chunks: List[bytes] = []
        total = 0
        while True:
            block = os.read(fd, 65536)
            if not block:
                break
            total += len(block)
            if total > max_bytes:
                raise HelperInputError(f"{label} exceeds {max_bytes} byte limit: {path}")
            chunks.append(block)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _read_regular_text(path: str, max_bytes: int, label: str = "file") -> str:
    raw = _read_regular_bytes(path, max_bytes, label=label)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HelperInputError(f"{label} is not valid UTF-8: {exc}") from exc


def _walk_repo_files(repo_root: str) -> Iterable[Tuple[str, str]]:
    """Yield (rel_posix_path, abs_path) for non-symbolic-link files inside repo_root."""
    for dirpath, dirnames, filenames in os.walk(repo_root, topdown=True, followlinks=False):
        kept_dirs: List[str] = []
        for d in sorted(dirnames):
            if d in SKIP_DIRS:
                continue
            full_d = os.path.join(dirpath, d)
            if os.path.islink(full_d):
                continue
            if not _is_contained(repo_root, os.path.realpath(full_d)):
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            full_f = os.path.join(dirpath, fname)
            if os.path.islink(full_f):
                continue
            real_f = os.path.realpath(full_f)
            if not _is_contained(repo_root, real_f):
                continue
            rel = os.path.relpath(full_f, repo_root).replace(os.sep, "/")
            yield rel, full_f


# ---------------------------------------------------------------------------
# Subcommand 1: deps
# ---------------------------------------------------------------------------

def _strip_jsonc_comments(text: str) -> str:
    """Strip // and /* */ comments outside string literals."""
    out: List[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch == '"':
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == '"':
                    break
                j += 1
            out.append(text[i : j + 1])
            i = j + 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i + 2)
            if nl == -1:
                break
            out.append("\n")
            i = nl + 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _strip_jsonc(text: str) -> str:
    """Strip //, /* */ comments first, then trailing commas outside string literals."""
    cleaned = _strip_jsonc_comments(text)
    out: List[str] = []
    n = len(cleaned)
    i = 0
    while i < n:
        ch = cleaned[i]
        if ch == '"':
            j = i + 1
            while j < n:
                if cleaned[j] == "\\":
                    j += 2
                    continue
                if cleaned[j] == '"':
                    break
                j += 1
            out.append(cleaned[i : j + 1])
            i = j + 1
        elif ch == ",":
            j = i + 1
            while j < n and cleaned[j].isspace():
                j += 1
            if j < n and cleaned[j] in ("}", "]"):
                i += 1
            else:
                out.append(ch)
                i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _parse_package_lock(text: str) -> List[Tuple[str, str, str]]:
    data = json.loads(text)
    if not isinstance(data, dict):
        return []
    out: List[Tuple[str, str, str]] = []
    packages = data.get("packages")
    if isinstance(packages, dict) and packages:
        for key, val in packages.items():
            if not key or not isinstance(val, dict):
                continue
            version = val.get("version")
            if not isinstance(version, str) or not version:
                continue
            name = val.get("name")
            if not isinstance(name, str) or not name:
                name = key.split("node_modules/")[-1]
            if name:
                out.append(("npm", name, version))
        return out

    stack: List[Any] = [data.get("dependencies")]
    while stack:
        deps = stack.pop()
        if not isinstance(deps, dict):
            continue
        for name, val in deps.items():
            if not isinstance(val, dict):
                continue
            ver = val.get("version")
            if isinstance(ver, str) and ver:
                out.append(("npm", name, ver))
            nested = val.get("dependencies")
            if isinstance(nested, dict):
                stack.append(nested)
    return out


def _parse_package_json(text: str) -> List[Tuple[str, str, str]]:
    data = json.loads(text)
    if not isinstance(data, dict):
        return []
    out: List[Tuple[str, str, str]] = []
    for section in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
        deps = data.get(section)
        if isinstance(deps, dict):
            for name, ver in deps.items():
                if isinstance(name, str) and isinstance(ver, str):
                    out.append(("npm", name, ver))
    return out


def _parse_pnpm_lock(text: str) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    section: Optional[str] = None
    pkg_re = re.compile(r"^ {2}['\"]?/?((?:@[^@/\s'\"]+/)?[^@/\s'\":(]+)[@/]([0-9][^\s'\":(/]*)")
    for line in text.splitlines():
        if line and not line[0].isspace() and not line.startswith("#"):
            section = line.split(":", 1)[0].strip()
            continue
        if section != "packages":
            continue
        m = pkg_re.match(line)
        if m:
            ver = re.sub(r"_[A-Za-z@].*$", "", m.group(2))
            out.append(("npm", m.group(1), ver))
    return out


def _split_outside_quotes(header: str) -> List[str]:
    parts: List[str] = []
    buf: List[str] = []
    quote: Optional[str] = None
    for ch in header:
        if quote is not None:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
            buf.append(ch)
        elif ch == ",":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def _parse_yarn_lock(text: str) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    current_names: List[str] = []
    ver_re = re.compile(r'^ {2}version:?\s+"?([^"\s]+)"?')
    for line in text.splitlines():
        if line and not line[0].isspace() and not line.startswith("#") and line.endswith(":"):
            if line.startswith("__metadata:"):
                current_names = []
                continue
            header = line[:-1]
            names: List[str] = []
            for part in _split_outside_quotes(header):
                item = part.strip().strip('"').strip("'")
                item = re.sub(r"@(?:npm:)?[^@]*$", "", item)
                if item and item not in names:
                    names.append(item)
            current_names = names
            continue
        m = ver_re.match(line)
        if m and current_names:
            ver = m.group(1)
            for name in current_names:
                out.append(("npm", name, ver))
            current_names = []
    return out


def _parse_bun_lock(text: str) -> List[Tuple[str, str, str]]:
    data = json.loads(_strip_jsonc(text))
    if not isinstance(data, dict):
        return []
    out: List[Tuple[str, str, str]] = []
    packages = data.get("packages")
    if isinstance(packages, dict):
        for val in packages.values():
            if not isinstance(val, list) or not val or not isinstance(val[0], str):
                continue
            spec = val[0]
            at = spec.find("@", 1)
            if at > 0:
                out.append(("npm", spec[:at], spec[at + 1 :]))
    return out


def _parse_requirements_txt(text: str) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    joined_lines: List[str] = []
    buf = ""
    for raw in text.splitlines():
        stripped = raw.rstrip()
        if stripped.endswith("\\"):
            buf += stripped[:-1] + " "
        else:
            joined_lines.append(buf + raw)
            buf = ""
    if buf:
        joined_lines.append(buf)

    req_re = re.compile(
        r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*(?:(===|==|!=|<=|>=|~=|<|>)\s*([^\s;,#]+))?"
    )
    for line in joined_lines:
        clean = re.sub(r"\s#.*$", "", line).strip()
        if not clean or clean.startswith("#") or clean.startswith("-"):
            continue
        m = req_re.match(clean)
        if m:
            name = m.group(1).lower()
            op = m.group(2) or ""
            ver = m.group(3) or ""
            version = ver if op == "==" else (f"{op}{ver}" if ver else "")
            out.append(("pypi", name, version))
    return out


def _parse_toml_array_deps(block: str) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    dep_re = re.compile(
        r"([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*(?:(===|==|!=|<=|>=|~=|<|>)\s*([^;,\s\"']+))?"
    )
    for item in re.findall(r'"([^"]+)"|\'([^\']+)\'', block):
        spec = (item[0] or item[1]).strip()
        if not spec:
            continue
        m = dep_re.match(spec)
        if m:
            op = m.group(2) or ""
            ver = m.group(3) or ""
            version = ver if op == "==" else (f"{op}{ver}" if ver else "")
            out.append(("pypi", m.group(1).lower(), version))
    return out


def _strip_toml_comment(line: str) -> str:
    """Strip the first unquoted # comment in linear O(N) time."""
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(line):
        if in_double:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
        elif in_single:
            if ch == "'":
                in_single = False
        else:
            if ch == '"':
                in_double = True
            elif ch == "'":
                in_single = True
            elif ch == "#":
                return line[:idx]
    return line


def _parse_pyproject_toml(text: str) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    section = ""
    in_array = False
    array_buf: List[str] = []
    bracket_depth = 0

    for raw in text.splitlines():
        no_comment = _strip_toml_comment(raw)
        stripped = no_comment.strip()
        if not stripped:
            continue
        if in_array:
            array_buf.append(stripped)
            bracket_depth += stripped.count("[") - stripped.count("]")
            if bracket_depth <= 0:
                out.extend(_parse_toml_array_deps(" ".join(array_buf)))
                in_array = False
                array_buf = []
                bracket_depth = 0
            continue

        sec_m = re.match(r"^\[([^\]]+)\]\s*$", stripped)
        if sec_m:
            section = sec_m.group(1).strip()
            continue

        if section == "project" and re.match(r"^dependencies\s*=\s*\[", stripped):
            rest = stripped.split("=", 1)[1].strip()
            bracket_depth = rest.count("[") - rest.count("]")
            if bracket_depth <= 0:
                out.extend(_parse_toml_array_deps(rest))
                bracket_depth = 0
            else:
                in_array = True
                array_buf = [rest]
            continue

        if section in ("project.optional-dependencies", "dependency-groups") and "=" in stripped and "[" in stripped:
            rest = stripped.split("=", 1)[1].strip()
            if rest.startswith("["):
                bracket_depth = rest.count("[") - rest.count("]")
                if bracket_depth <= 0:
                    out.extend(_parse_toml_array_deps(rest))
                    bracket_depth = 0
                else:
                    in_array = True
                    array_buf = [rest]
                continue

        if section == "tool.poetry.dependencies" or section == "tool.poetry.dev-dependencies" or re.match(
            r"^tool\.poetry\.group\.[^.]+\.dependencies$", section
        ):
            kv = re.match(r'^([A-Za-z0-9][A-Za-z0-9._-]*)\s*=\s*(.+)$', stripped)
            if kv:
                pkg = kv.group(1).lower()
                if pkg == "python":
                    continue
                rhs = kv.group(2).strip()
                ver_m = re.search(r'version\s*=\s*["\']([^"\']+)["\']', rhs)
                if ver_m:
                    out.append(("pypi", pkg, ver_m.group(1)))
                else:
                    str_m = re.match(r'^["\']([^"\']+)["\']$', rhs)
                    out.append(("pypi", pkg, str_m.group(1) if str_m else ""))
    return out


def _parse_toml_package_blocks(text: str, ecosystem: str) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    name_re = re.compile(r'^name\s*=\s*["\']([^"\']+)["\']', re.M)
    ver_re = re.compile(r'^version\s*=\s*["\']([^"\']+)["\']', re.M)
    for chunk in re.split(r"^\[\[package\]\]\s*$", text, flags=re.M)[1:]:
        nm = name_re.search(chunk)
        vm = ver_re.search(chunk)
        if nm and vm:
            name = nm.group(1).lower() if ecosystem == "pypi" else nm.group(1)
            out.append((ecosystem, name, vm.group(1)))
    return out


def _parse_cargo_toml(text: str) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    section = ""
    dep_sec_re = re.compile(r"(?:^|\.)(?:dev-|build-|workspace\.)?dependencies$")
    named_dep_re = re.compile(r"^(?:dev-|build-|workspace\.)?dependencies\.([A-Za-z0-9_-]+)$")
    for raw in text.splitlines():
        stripped = _strip_toml_comment(raw).strip()
        if not stripped:
            continue
        sec_m = re.match(r"^\[([^\]]+)\]\s*$", stripped)
        if sec_m:
            section = sec_m.group(1).strip()
            continue
        named = named_dep_re.match(section)
        if named:
            vm = re.match(r'^version\s*=\s*["\']([^"\']+)["\']', stripped)
            if vm:
                out.append(("cargo", named.group(1), vm.group(1)))
            continue
        if dep_sec_re.search(section):
            kv = re.match(r"^([A-Za-z0-9_-]+)\s*=\s*(.+)$", stripped)
            if kv:
                rhs = kv.group(2).strip()
                vm = re.search(r'version\s*=\s*["\']([^"\']+)["\']', rhs)
                if vm:
                    out.append(("cargo", kv.group(1), vm.group(1)))
                else:
                    sm = re.match(r'^["\']([^"\']+)["\']$', rhs)
                    out.append(("cargo", kv.group(1), sm.group(1) if sm else ""))
    return out


def _parse_go_mod(text: str) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    in_block = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        if re.match(r"^require\s*\($", line):
            in_block = True
            continue
        if in_block and line == ")":
            in_block = False
            continue
        pat = r"^(\S+)\s+(v\S+)" if in_block else r"^require\s+(\S+)\s+(v\S+)"
        m = re.match(pat, line)
        if m:
            ver = m.group(2).replace("+incompatible", "")
            out.append(("go", m.group(1), ver))
    return out


def _parse_go_sum(text: str) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    seen: Set[Tuple[str, str]] = set()
    line_re = re.compile(r"^(\S+)\s+(v[^\s/]+?)(?:/go\.mod)?\s+h1:")
    for raw in text.splitlines():
        m = line_re.match(raw.strip())
        if m:
            pair = (m.group(1), m.group(2).replace("+incompatible", ""))
            if pair not in seen:
                seen.add(pair)
                out.append(("go", pair[0], pair[1]))
    return out


def _parse_gemfile_lock(text: str) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    in_specs = False
    gem_re = re.compile(r"^ {4}([^\s(]+) \(([^)]+)\)$")
    for line in text.splitlines():
        if line and not line[0].isspace():
            in_specs = False
            continue
        if line.strip() == "specs:":
            in_specs = True
            continue
        if in_specs:
            m = gem_re.match(line)
            if m:
                ver = m.group(2).split("-", 1)[0]
                out.append(("rubygems", m.group(1), ver))
    return out


def _parse_composer_lock(text: str) -> List[Tuple[str, str, str]]:
    data = json.loads(text)
    if not isinstance(data, dict):
        return []
    out: List[Tuple[str, str, str]] = []
    for group in ("packages", "packages-dev"):
        items = data.get(group)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            ver = item.get("version")
            if isinstance(name, str) and name and isinstance(ver, str):
                clean_ver = re.sub(r"^v(?=\d)", "", ver)
                out.append(("packagist", name, clean_ver))
    return out


def _parse_pom_xml(text: str) -> List[Tuple[str, str, str]]:
    if re.search(r"<!(?:DOCTYPE|ENTITY)\b", text, re.I):
        raise ValueError("DTD/ENTITY declarations disallowed")
    out: List[Tuple[str, str, str]] = []
    root = ET.fromstring(text)
    for elem in root.iter():
        tag = elem.tag.rsplit("}", 1)[-1]
        if tag != "dependency":
            continue
        fields: Dict[str, str] = {}
        for child in elem:
            ctag = child.tag.rsplit("}", 1)[-1]
            if ctag in ("groupId", "artifactId", "version") and child.text:
                fields[ctag] = child.text.strip()
        group = fields.get("groupId", "")
        artifact = fields.get("artifactId", "")
        version = fields.get("version", "")
        if group and artifact:
            out.append(("maven", f"{group}:{artifact}", version))
    return out


def _parse_gradle(text: str) -> List[Tuple[str, str, str]]:
    out: List[Tuple[str, str, str]] = []
    dep_re = re.compile(r"""["']([A-Za-z0-9_.-]+):([A-Za-z0-9_.-]+)(?::([^"'\s]+))?["']""")
    for m in dep_re.finditer(text):
        out.append(("maven", f"{m.group(1)}:{m.group(2)}", m.group(3) or ""))
    return out


def _parse_nuget_lock(text: str) -> List[Tuple[str, str, str]]:
    data = json.loads(text)
    if not isinstance(data, dict):
        return []
    out: List[Tuple[str, str, str]] = []
    deps = data.get("dependencies")
    if isinstance(deps, dict):
        for framework_deps in deps.values():
            if not isinstance(framework_deps, dict):
                continue
            for name, info in framework_deps.items():
                if isinstance(info, dict) and isinstance(info.get("resolved"), str):
                    out.append(("nuget", name, info["resolved"]))
    return out


MANIFEST_PARSERS: Dict[str, Callable[[str], List[Tuple[str, str, str]]]] = {
    "package-lock.json": _parse_package_lock,
    "pnpm-lock.yaml": _parse_pnpm_lock,
    "yarn.lock": _parse_yarn_lock,
    "bun.lock": _parse_bun_lock,
    "package.json": _parse_package_json,
    "requirements.txt": _parse_requirements_txt,
    "pyproject.toml": _parse_pyproject_toml,
    "poetry.lock": lambda t: _parse_toml_package_blocks(t, "pypi"),
    "uv.lock": lambda t: _parse_toml_package_blocks(t, "pypi"),
    "Cargo.lock": lambda t: _parse_toml_package_blocks(t, "cargo"),
    "Cargo.toml": _parse_cargo_toml,
    "go.mod": _parse_go_mod,
    "go.sum": _parse_go_sum,
    "Gemfile.lock": _parse_gemfile_lock,
    "composer.lock": _parse_composer_lock,
    "pom.xml": _parse_pom_xml,
    "build.gradle": _parse_gradle,
    "build.gradle.kts": _parse_gradle,
    "packages.lock.json": _parse_nuget_lock,
}


def run_deps(repo_root: str) -> Dict[str, Any]:
    manifests: List[str] = []
    unique_packages: Set[Tuple[str, str, str, str]] = set()
    parser_hits: List[Dict[str, str]] = []
    seen_hits: Set[Tuple[str, str, str, str, str]] = set()

    for rel, full_path in _walk_repo_files(repo_root):
        base = os.path.basename(rel)
        parser = MANIFEST_PARSERS.get(base)
        if parser is None and re.fullmatch(r"requirements[-_.][A-Za-z0-9._-]+\.txt", base):
            parser = _parse_requirements_txt
        if parser is None:
            continue
        try:
            text = _read_regular_text(full_path, MAX_MANIFEST_BYTES, label=rel)
        except HelperInputError:
            continue
        try:
            entries = parser(text)
        except (ValueError, ET.ParseError, RecursionError):
            manifests.append(rel)
            continue

        manifests.append(rel)
        for eco, pkg, ver in entries:
            unique_packages.add((eco, pkg, ver, rel))
            category = _match_parser_category(eco, pkg)
            if category:
                hit_key = (eco, pkg, ver, category, rel)
                if hit_key not in seen_hits:
                    seen_hits.add(hit_key)
                    parser_hits.append({
                        "ecosystem": eco,
                        "package": pkg,
                        "version": ver,
                        "category": category,
                        "manifest": rel,
                    })

    manifests.sort()
    parser_hits.sort(key=lambda h: (h["ecosystem"], h["package"], h["version"], h["category"], h["manifest"]))
    return {
        "schema_version": SCHEMA_VERSION,
        "offline": True,
        "manifests": manifests,
        "total_packages": len(unique_packages),
        "parser_hits": parser_hits,
    }


# ---------------------------------------------------------------------------
# Subcommand 2: seeds
# ---------------------------------------------------------------------------

HISTORY_FIX_RE = re.compile(
    r"\b(?:fix(?:e[ds]|ing)?|patch(?:e[ds]|ing)?|prevent(?:s|ed|ing)?|harden(?:s|ed|ing)?|"
    r"restrict(?:s|ed|ing)?|reject(?:s|ed|ing)?|block(?:s|ed|ing)?|guard(?:s|ed|ing)?|"
    r"enforc(?:e[ds]?|ing)|protect(?:s|ed|ing)?|mitigat(?:e[ds]?|ing))\b",
    re.I,
)
HISTORY_SEC_RE = re.compile(
    r"\b(?:vuln(?:erabilit(?:y|ies))?|cve-\d{4}-\d+|ghsa-[\w-]+|xss|csrf|ssrf|idor|"
    r"auth(?:enticat(?:ion|ed)|oriz(?:ation|ed))?|bypass(?:e[ds]|ing)?|inject(?:ion|ed)?|"
    r"traversal|sym[l]inks?|races?|overflows?|secrets?|leaks?|sanitiz(?:e[ds]?|ation)|"
    r"sanitis(?:e[ds]?|ation)|escap(?:e[ds]?|ing)|acl|rbac|permissions?|sandbox(?:es|ed|ing)?)\b",
    re.I,
)

INVARIANT_PATTERNS = re.compile(
    r"(?:"
    r"\bonly\s+admin[s]?\b|"
    r"\bnever\s+executes?\b|"
    r"\bread[- ]only\b|"
    r"\bmust\s+be\s+authenticated\b|"
    r"\bisolated\s+per\s+tenant\b|"
    r"\bcannot\s+access\b|"
    r"\brejects?\s+sym[l]inks?\b|"
    r"\bvalidated\s+before\b|"
    r"\bmust\s+verify\b|"
    r"\bnever\s+trusts?\b"
    r")",
    re.I,
)

SOURCE_EXTS = frozenset({".js", ".ts", ".tsx", ".jsx", ".py", ".go", ".rb", ".php", ".java", ".rs"})

ROUTE_LINE_PATTERNS = (
    # Express / Fastify / Hono / Koa
    re.compile(r"""\b(?:app|router|server|fastify|api|route)\.(get|post|put|patch|delete|all|use)\s*\(\s*['"`]([^'"`]+)['"`]""", re.I),
    # Python FastAPI / Flask / Blueprint
    re.compile(r"""^\s*@(?:app|router|bp|blueprint|api)\.(get|post|put|patch|delete|route)\s*\(\s*['"]([^'"]+)['"]"""),
    # Go chi / gin / echo / fiber / gorilla / net/http
    re.compile(r"""\b(?:r|router|e|app|mux|group)\.(Get|Post|Put|Patch|Delete|GET|POST|PUT|PATCH|DELETE|Handle|HandleFunc)\s*\(\s*"([^"]+)"""),
    re.compile(r"""\bhttp\.HandleFunc\s*\(\s*"([^"]+)"""),
    # Ruby Sinatra / Rails
    re.compile(r"""^\s*(?:get|post|put|patch|delete)\s+['"]([^'"]+)['"]"""),
    # PHP Laravel / Slim
    re.compile(r"""\bRoute::(get|post|put|patch|delete)\s*\(\s*['"]([^'"]+)['"]"""),
    # Java Spring
    re.compile(r"""^\s*@(?:Get|Post|Put|Delete|Patch|Request)Mapping\s*\(\s*(?:value\s*=\s*)?["']([^"']+)["']"""),
    # Rust Axum / Actix
    re.compile(r"""\.(?:route)\s*\(\s*"([^"]+)"""),
    re.compile(r"""^\s*#\[(?:get|post|put|patch|delete)\(\s*"([^"]+)"\s*\)\]"""),
)

GUARD_TOKEN_RE = re.compile(
    r"(@PreAuthorize\b|Depends\s*\(\s*get_current_user\s*\)|"
    r"\b(?:requireAuth|require_auth|authenticate|authMiddleware|auth_middleware|"
    r"login_required|authorize|authz|guard|isAuthenticated|ensureAuthenticated|"
    r"verifyToken|requireAdmin|checkAuth|withAuth|authRequired|auth_required)\b)"
)


def _run_git(repo_root: str, args: Sequence[str]) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["LC_ALL"] = "C"
    return subprocess.run(
        ["git", "-C", repo_root, *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


def _collect_history_seeds(repo_root: str, max_commits: int) -> Tuple[bool, List[Dict[str, Any]]]:
    probe = _run_git(repo_root, ["rev-parse", "--is-inside-work-tree"])
    if probe.returncode != 0 or probe.stdout.strip() != "true":
        return False, []

    log_proc = _run_git(
        repo_root,
        [
            "log",
            "-n",
            str(max_commits),
            "--no-merges",
            "--format=%x1e%H%x1f%cs%x1f%s",
            "--name-only",
        ],
    )
    if log_proc.returncode != 0:
        return True, []

    seeds: List[Dict[str, Any]] = []
    for record in log_proc.stdout.split("\x1e"):
        record = record.strip("\n")
        if not record:
            continue
        lines = record.splitlines()
        header = lines[0]
        parts = header.split("\x1f")
        if len(parts) < 3:
            continue
        sha, date_str, subject = parts[0], parts[1], parts[2]
        if not (HISTORY_FIX_RE.search(subject) and HISTORY_SEC_RE.search(subject)):
            continue
        files = sorted({f.strip() for f in lines[1:] if f.strip()})
        seeds.append({
            "commit": sha,
            "date": date_str,
            "subject": subject,
            "files": files,
        })
    return True, seeds


def _is_invariant_doc(rel: str) -> bool:
    base = os.path.basename(rel)
    if re.fullmatch(r"(?:README|SECURITY)(?:[._-][^/]*)?\.md", base, re.I):
        return True
    parts = rel.split("/")
    return len(parts) >= 2 and parts[0].lower() == "docs" and base.lower().endswith(".md")


def _collect_stated_invariants(repo_root: str) -> List[Dict[str, Any]]:
    candidates: List[Tuple[str, str]] = []
    for rel, full_path in _walk_repo_files(repo_root):
        if _is_invariant_doc(rel):
            candidates.append((rel, full_path))
        if len(candidates) >= MAX_INVARIANT_FILES:
            break

    results: List[Dict[str, Any]] = []
    for rel, full_path in candidates:
        try:
            text = _read_regular_text(full_path, MAX_INVARIANT_BYTES, label=rel)
        except HelperInputError:
            continue
        in_fence = False
        for idx, raw in enumerate(text.splitlines(), start=1):
            stripped = raw.strip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence or not stripped:
                continue
            if INVARIANT_PATTERNS.search(stripped):
                results.append({
                    "path": rel,
                    "line": idx,
                    "text": stripped[:200],
                })
    return results


def _extract_route_label(line: str) -> Optional[str]:
    for pat in ROUTE_LINE_PATTERNS:
        m = pat.search(line)
        if m:
            groups = [g for g in m.groups() if g]
            if len(groups) >= 2:
                return f"{groups[0].upper()} {groups[1]}"
            if len(groups) == 1:
                return groups[0]
    return None


def _collect_route_outliers(repo_root: str) -> List[Dict[str, Any]]:
    outliers: List[Dict[str, Any]] = []
    for rel, full_path in _walk_repo_files(repo_root):
        _, ext = os.path.splitext(rel)
        if ext.lower() not in SOURCE_EXTS:
            continue
        try:
            text = _read_regular_text(full_path, MAX_ROUTE_FILE_BYTES, label=rel)
        except HelperInputError:
            continue

        lines = text.splitlines()
        routes: List[Dict[str, Any]] = []
        route_indices: Set[int] = set()
        line_labels: Dict[int, str] = {}
        for idx, line in enumerate(lines):
            label = _extract_route_label(line)
            if label:
                route_indices.add(idx)
                line_labels[idx] = label

        for idx in sorted(route_indices):
            label = line_labels[idx]
            window_lines: List[str] = []
            # Look back at most 2 lines for stacked decorators/annotations only.
            back = idx - 1
            while back >= max(0, idx - 2) and back not in route_indices:
                bstrip = lines[back].strip()
                if not bstrip or not (bstrip.startswith("@") or bstrip.startswith("#[")):
                    break
                window_lines.append(lines[back])
                back -= 1
            window_lines.append(lines[idx])
            # Look forward up to 4 lines, stopping before the next route declaration.
            for fwd in range(idx + 1, min(len(lines), idx + 5)):
                if fwd in route_indices:
                    break
                window_lines.append(lines[fwd])

            window = "\n".join(window_lines)
            tokens = [re.sub(r"\s+", "", m.group(1)) for m in GUARD_TOKEN_RE.finditer(window)]
            routes.append({
                "line": idx + 1,
                "route": label,
                "tokens": set(tokens),
            })

        total = len(routes)
        if total < 3:
            continue

        token_counts: Dict[str, int] = {}
        for r in routes:
            for tok in r["tokens"]:
                token_counts[tok] = token_counts.get(tok, 0) + 1

        if not token_counts:
            continue

        top_guard, top_count = max(token_counts.items(), key=lambda kv: (kv[1], kv[0]))
        if top_count * 10 < 6 * total:
            continue

        for r in routes:
            if not r["tokens"]:
                outliers.append({
                    "path": rel,
                    "line": r["line"],
                    "route": r["route"],
                    "sibling_guard": top_guard,
                    "note": "heuristic_lead_only",
                })
    return outliers


def run_seeds(repo_root: str, max_commits: int) -> Dict[str, Any]:
    git_available, history_seeds = _collect_history_seeds(repo_root, max_commits)
    stated_invariants = _collect_stated_invariants(repo_root)
    route_outliers = _collect_route_outliers(repo_root)
    return {
        "schema_version": SCHEMA_VERSION,
        "offline": True,
        "git_available": git_available,
        "history_seeds": history_seeds,
        "stated_invariants": stated_invariants,
        "route_outliers": route_outliers,
    }


# ---------------------------------------------------------------------------
# Subcommand 3: diff-packet
# ---------------------------------------------------------------------------

SECRET_EXACT_NAMES = frozenset({
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    ".netrc",
    "_netrc",
    ".npmrc",
    ".pypirc",
    ".dockercfg",
})
ENV_EXAMPLES = frozenset({".env.example", ".env.sample", ".env.template"})
ALWAYS_REVIEW_BASENAMES = frozenset({"AGENTS.md", "CLAUDE.md", "GEMINI.md", "SKILL.md", "CODEOWNERS"})
VENDOR_DIRS = frozenset({"node_modules", "vendor", "dist", "target", ".venv"})
LOCKFILE_NAMES = frozenset({
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "Cargo.lock",
    "poetry.lock",
    "go.sum",
    "uv.lock",
    "composer.lock",
    "Gemfile.lock",
})
TEST_DIRS = frozenset({
    "test",
    "tests",
    "__tests__",
    "testing",
    "testdata",
    "test-data",
    "fixtures",
    "e2e",
    "integration-tests",
    "test-fixtures",
    "unittests",
})
TEST_FILE_RE = re.compile(
    r"(?:_test\.[^/]+|_spec\.rb|\.(?:test|spec)\.[cm]?[jt]sx?|^test_[^/]+\.py$|"
    r"^conftest\.py$|Tests?\.(?:java|kt|kts|scala|groovy|php|cs|swift)$)"
)


def _is_secret_path(rel_path: str) -> bool:
    if not rel_path:
        return False
    parts = rel_path.replace("\\", "/").split("/")
    if any(p.lower() == ".ssh" for p in parts):
        return True
    base = parts[-1]
    low = base.lower()
    if low == ".env" or (low.startswith(".env.") and low not in ENV_EXAMPLES):
        return True
    return base in SECRET_EXACT_NAMES or low in SECRET_EXACT_NAMES


def _is_always_review(rel_path: str) -> bool:
    parts = rel_path.replace("\\", "/").split("/")
    base = parts[-1]
    if base in ALWAYS_REVIEW_BASENAMES:
        return True
    if ".github" in parts:
        gh_idx = parts.index(".github")
        rest = parts[gh_idx + 1 :]
        if not rest:
            return True
        if rest[0] in ("ISSUE_TEMPLATE", "PULL_REQUEST_TEMPLATE"):
            return False
        if rest[0] in ("ISSUE_TEMPLATE.md", "PULL_REQUEST_TEMPLATE.md"):
            return False
        return True
    return False


def _is_vendor_or_lockfile(rel_path: str) -> Optional[str]:
    parts = rel_path.replace("\\", "/").split("/")
    if any(p in VENDOR_DIRS for p in parts[:-1]):
        return "vendor_build"
    if parts[-1] in LOCKFILE_NAMES:
        return "lockfile"
    return None


def _is_test_path(rel_path: str) -> bool:
    parts = rel_path.replace("\\", "/").split("/")
    if any(p.lower() in TEST_DIRS for p in parts[:-1]):
        return True
    return bool(TEST_FILE_RE.search(parts[-1]))


def _run_git_bytes(repo_root: str, args: Sequence[str]) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["LC_ALL"] = "C"
    return subprocess.run(
        ["git", "-C", repo_root, *args],
        capture_output=True,
        env=env,
        timeout=30,
    )


def _parse_name_status_z(raw: bytes) -> List[Dict[str, Optional[str]]]:
    tokens = raw.decode("utf-8", errors="replace").split("\0")
    entries: List[Dict[str, Optional[str]]] = []
    i = 0
    while i < len(tokens):
        status = tokens[i]
        if not status:
            i += 1
            continue
        if status.startswith(("R", "C")):
            if i + 2 >= len(tokens):
                break
            old_path = tokens[i + 1]
            new_path = tokens[i + 2]
            entries.append({"status": status[0], "old_path": old_path, "path": new_path})
            i += 3
        else:
            if i + 1 >= len(tokens):
                break
            path = tokens[i + 1]
            entries.append({"status": status[0], "old_path": None, "path": path})
            i += 2
    return entries


def _parse_numstat_z(raw: bytes) -> Dict[str, Tuple[Optional[int], Optional[int], bool]]:
    tokens = raw.decode("utf-8", errors="replace").split("\0")
    stats: Dict[str, Tuple[Optional[int], Optional[int], bool]] = {}
    i = 0
    while i < len(tokens):
        rec = tokens[i]
        if not rec:
            i += 1
            continue
        parts = rec.split("\t", 2)
        if len(parts) < 3:
            i += 1
            continue
        added_s, deleted_s, path_part = parts
        is_binary = added_s == "-" and deleted_s == "-"
        added = None if is_binary else int(added_s)
        deleted = None if is_binary else int(deleted_s)
        if path_part == "":
            # Rename entry in numstat -z: "<added>\t<deleted>\t\0<old>\0<new>\0"
            if i + 2 < len(tokens):
                new_path = tokens[i + 2]
                stats[new_path] = (added, deleted, is_binary)
                i += 3
                continue
        else:
            stats[path_part] = (added, deleted, is_binary)
        i += 1
    return stats


def _read_base_threat_model(repo_root: str, merge_base: str) -> Optional[str]:
    ls_proc = _run_git(repo_root, ["ls-tree", merge_base, "--", "THREAT-MODEL.md"])
    if ls_proc.returncode != 0:
        return None
    line = ls_proc.stdout.strip()
    if not (line.startswith("100644 blob ") or line.startswith("100755 blob ")):
        return None
    proc = _run_git_bytes(repo_root, ["show", f"{merge_base}:THREAT-MODEL.md"])
    if proc.returncode != 0:
        return None
    raw = proc.stdout[:MAX_THREAT_MODEL_BYTES]
    return raw.decode("utf-8", errors="replace")


def run_diff_packet(
    repo_root: str,
    base_ref: str,
    head_ref: str,
    max_bytes: int,
    include_tests: bool,
    allow_truncate: bool,
) -> Tuple[int, Dict[str, Any]]:
    resolved_refs: Dict[str, str] = {}
    for ref in (base_ref, head_ref):
        if not ref or ref.startswith("-") or any(ch.isspace() for ch in ref):
            raise HelperInputError(f"invalid git ref {ref!r}")
        res = _run_git(repo_root, ["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"])
        sha = res.stdout.strip()
        if res.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40,64}", sha):
            raise HelperInputError(f"cannot resolve git ref {ref!r} in {repo_root}")
        resolved_refs[ref] = sha

    base_sha = resolved_refs[base_ref]
    head_sha = resolved_refs[head_ref]

    mb_res = _run_git(repo_root, ["merge-base", base_sha, head_sha])
    merge_base = mb_res.stdout.strip()
    if mb_res.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40,64}", merge_base):
        raise HelperInputError(f"cannot compute merge-base for {base_ref!r} and {head_ref!r}")

    git_common = [
        "-c", "core.quotepath=off",
        "--literal-pathspecs",
        "--no-pager",
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-color",
    ]
    ns_proc = _run_git_bytes(repo_root, [*git_common, "--name-status", "-z", f"{merge_base}..{head_sha}"])
    if ns_proc.returncode != 0:
        raise HelperInputError("git diff --name-status failed")
    num_proc = _run_git_bytes(repo_root, [*git_common, "--numstat", "-z", f"{merge_base}..{head_sha}"])
    if num_proc.returncode != 0:
        raise HelperInputError("git diff --numstat failed")

    entries = _parse_name_status_z(ns_proc.stdout)
    stats = _parse_numstat_z(num_proc.stdout)

    included: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    secret_paths: Set[str] = set()
    all_paths: Set[str] = set()

    for entry in sorted(entries, key=lambda e: e["path"] or ""):
        path = entry["path"] or ""
        old_path = entry["old_path"]
        if path:
            all_paths.add(path)
        if old_path:
            all_paths.add(old_path)
        status = entry["status"] or "M"
        added, deleted, is_binary = stats.get(path, (None, None, False))

        if _is_secret_path(path) or (old_path and _is_secret_path(old_path)):
            if path:
                secret_paths.add(path)
            if old_path:
                secret_paths.add(old_path)
            excluded.append({"path": path, "status": status, "reason": "secret"})
            continue
        if status == "D":
            excluded.append({"path": path, "status": status, "reason": "deleted"})
            continue
        if is_binary:
            excluded.append({"path": path, "status": status, "reason": "binary"})
            continue

        always = _is_always_review(path)
        vendor_reason = _is_vendor_or_lockfile(path)
        if vendor_reason:
            excluded.append({"path": path, "status": status, "reason": vendor_reason})
            continue
        if not always and not include_tests and _is_test_path(path):
            excluded.append({"path": path, "status": status, "reason": "test"})
            continue

        included.append({
            "path": path,
            "old_path": old_path,
            "status": status,
            "added": added,
            "deleted": deleted,
            "always_review": always,
        })

    base_threat_model = _read_base_threat_model(repo_root, merge_base)

    secret_excludes = [f":(exclude,literal){p}" for p in sorted(secret_paths)]
    patches: List[Dict[str, Any]] = []
    truncated_files: List[str] = []
    total_bytes = 0
    truncated = False

    for item in included:
        path = item["path"]
        old_path = item["old_path"]
        if truncated:
            truncated_files.append(path)
            continue

        target_paths = {p for p in (path, old_path) if p}
        child_excludes = [
            f":(exclude,literal){other}"
            for other in sorted(all_paths)
            if other not in target_paths and any(other.startswith(tp + "/") for tp in target_paths)
        ]
        extra_excludes = sorted(set(secret_excludes) | set(child_excludes))

        if old_path or extra_excludes:
            pathspecs = [f":(literal){path}"]
            if old_path:
                pathspecs.insert(0, f":(literal){old_path}")
            diff_args = [
                "-c", "core.quotepath=off",
                "--no-pager",
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                "--no-color",
                f"{merge_base}..{head_sha}",
                "--",
                *pathspecs,
                *extra_excludes,
            ]
        else:
            diff_args = [*git_common, f"{merge_base}..{head_sha}", "--", path]

        diff_proc = _run_git_bytes(repo_root, diff_args)
        if diff_proc.returncode != 0:
            raise HelperInputError(f"git diff failed for {path!r}")
        patch_text = diff_proc.stdout.decode("utf-8", errors="replace")
        patch_size = len(patch_text.encode("utf-8"))
        if total_bytes + patch_size > max_bytes:
            truncated = True
            truncated_files.append(path)
            continue
        total_bytes += patch_size
        patches.append({"path": path, "status": item["status"], "diff": patch_text})

    # Clean internal helper key `old_path` when None for tidy JSON output.
    clean_included = [
        {k: v for k, v in item.items() if k != "old_path" or v is not None}
        for item in included
    ]

    payload: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "offline": True,
        "base": base_ref,
        "head": head_ref,
        "merge_base": merge_base,
        "max_bytes": max_bytes,
        "total_bytes": total_bytes,
        "truncated": truncated,
        "base_threat_model": base_threat_model,
        "included": clean_included,
        "excluded": excluded,
        "patches": patches,
        "truncated_files": truncated_files,
    }
    code = EXIT_TRUNCATED if (truncated and not allow_truncate) else EXIT_OK
    return code, payload


# ---------------------------------------------------------------------------
# Subcommand 4: verify-citations
# ---------------------------------------------------------------------------

def _is_safe_rel_path(value: Any) -> bool:
    if not isinstance(value, str) or not value or value.strip() != value:
        return False
    if "\\" in value or ":" in value or value.startswith(("/", "~")):
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return False
    parts = value.split("/")
    return all(part not in ("", ".", "..") for part in parts)


def _count_lines_bytes(raw: bytes) -> int:
    if not raw:
        return 0
    return raw.count(b"\n") + raw.count(b"\r") - raw.count(b"\r\n") + (0 if raw[-1] in (10, 13) else 1)


def _inspect_source_lines(repo_root: str, rel_path: str) -> Tuple[Optional[int], Optional[str]]:
    if not _is_safe_rel_path(rel_path):
        return None, f"unsafe repository-relative path {rel_path!r}"
    current = repo_root
    for part in rel_path.split("/"):
        current = os.path.join(current, part)
        if os.path.islink(current):
            return None, f"source path {rel_path!r} must not traverse a symbolic link"
    resolved = os.path.realpath(current)
    if not _is_contained(repo_root, resolved):
        return None, f"source path {rel_path!r} resolves outside repository root"
    if not os.path.exists(resolved):
        return None, f"source path {rel_path!r} does not exist"
    try:
        raw = _read_regular_bytes(resolved, MAX_SOURCE_BYTES, label=rel_path)
    except HelperInputError as exc:
        return None, str(exc)
    return _count_lines_bytes(raw), None


def _percent_encode_uri_path(rel_path: str) -> str:
    unreserved = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
    encoded_parts: List[str] = []
    for part in rel_path.split("/"):
        chars: List[str] = []
        for byte in part.encode("utf-8"):
            ch = chr(byte)
            chars.append(ch if ch in unreserved else f"%{byte:02X}")
        encoded_parts.append("".join(chars))
    return "/".join(encoded_parts)


def _sarif_level_and_props(finding: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    verdict = finding.get("verdict")
    props: Dict[str, Any] = {}
    if isinstance(verdict, str):
        props["verdict"] = verdict
    if verdict == "confirmed":
        sev = finding.get("severity")
        overall = sev.get("overall_severity") if isinstance(sev, dict) else (sev if isinstance(sev, str) else "")
        overall_low = str(overall).lower()
        if overall_low in ("critical", "high"):
            level = "error"
        elif overall_low == "medium":
            level = "warning"
        else:
            level = "note"
        if overall_low:
            props["severity"] = overall_low
        return level, props
    return "note", props


def _build_sarif(findings: List[Dict[str, Any]], include_rejected: bool) -> Dict[str, Any]:
    rules_map: Dict[str, Dict[str, Any]] = {}
    results: List[Dict[str, Any]] = []

    for idx, finding in enumerate(findings):
        verdict = finding.get("verdict")
        if verdict == "rejected" and not include_rejected:
            continue

        fp = finding.get("fingerprint")
        rule_id = fp if isinstance(fp, str) and fp else f"finding-{idx + 1}"
        title = finding.get("title") if isinstance(finding.get("title"), str) else rule_id
        desc = finding.get("description") if isinstance(finding.get("description"), str) else ""

        if rule_id not in rules_map:
            rules_map[rule_id] = {
                "id": rule_id,
                "name": rule_id,
                "shortDescription": {"text": title},
                "properties": {"tags": ["security"]},
            }

        msg_parts = [title]
        if desc and desc != title:
            msg_parts.append(desc)
        if verdict == "rejected" and isinstance(finding.get("reason"), str):
            msg_parts.append(f"Rejected: {finding['reason']}")
        elif verdict == "needs_validation" and isinstance(finding.get("claimed_root_cause"), str):
            msg_parts.append(f"Claimed root cause: {finding['claimed_root_cause']}")

        locations: List[Dict[str, Any]] = []
        seen_locs: Set[Tuple[str, int]] = set()
        for field in ("trace", "evidence"):
            items = finding.get(field)
            if not isinstance(items, list):
                continue
            for entry in items:
                if not isinstance(entry, dict):
                    continue
                fpath = entry.get("file")
                line = entry.get("line")
                if isinstance(fpath, str) and type(line) is int and (fpath, line) not in seen_locs:
                    seen_locs.add((fpath, line))
                    locations.append({
                        "physicalLocation": {
                            "artifactLocation": {"uri": _percent_encode_uri_path(fpath)},
                            "region": {"startLine": line},
                        }
                    })

        level, props = _sarif_level_and_props(finding)
        res_entry: Dict[str, Any] = {
            "ruleId": rule_id,
            "level": level,
            "message": {"text": " — ".join(msg_parts)},
            "locations": locations,
            "properties": props,
        }
        if isinstance(fp, str) and fp:
            res_entry["partialFingerprints"] = {"primaryLocationLineHash": fp}
        results.append(res_entry)

    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "orbyn-security-audit",
                        "version": "1",
                        "rules": list(rules_map.values()),
                    }
                },
                "results": results,
            }
        ],
    }


def run_verify_citations(
    repo_root: str,
    findings_path: str,
    emit_sarif: bool,
    include_rejected: bool,
) -> Tuple[int, Dict[str, Any]]:
    raw_text = _read_regular_text(findings_path, MAX_FINDINGS_BYTES, label="findings file")
    try:
        findings = json.loads(raw_text)
    except ValueError as exc:
        raise HelperInputError(f"findings file is not valid JSON: {exc}") from exc
    if not isinstance(findings, list):
        raise HelperInputError("findings JSON root must be a list")

    errors: List[str] = []
    inspected: Dict[str, Tuple[Optional[int], Optional[str]]] = {}
    checked_citations = 0

    def add_error(msg: str) -> None:
        if len(errors) < MAX_CITATION_ERRORS:
            errors.append(msg)

    for idx, finding in enumerate(findings):
        if not isinstance(finding, dict):
            add_error(f"$[{idx}]: finding must be an object")
            continue
        for field in ("trace", "evidence"):
            entries = finding.get(field)
            if entries is None:
                continue
            if not isinstance(entries, list):
                add_error(f"$[{idx}].{field}: must be a list")
                continue
            for entry_idx, entry in enumerate(entries):
                checked_citations += 1
                loc_label = f"$[{idx}].{field}[{entry_idx}]"
                if not isinstance(entry, dict):
                    add_error(f"{loc_label}: citation must be an object")
                    continue
                fpath = entry.get("file")
                line = entry.get("line")
                if not isinstance(fpath, str) or not fpath:
                    add_error(f"{loc_label}.file: must be a non-empty string")
                    continue
                if type(line) is not int or line < 1:
                    add_error(f"{loc_label}.line: must be an integer >= 1")
                    continue

                if fpath not in inspected:
                    inspected[fpath] = _inspect_source_lines(repo_root, fpath)
                line_count, err = inspected[fpath]
                if err is not None:
                    add_error(f"{loc_label}.file: {err}")
                elif line_count is None or line > line_count:
                    add_error(
                        f"{loc_label}.line: line {line} is out of range for {fpath!r} ({line_count} lines)"
                    )

    if errors:
        return EXIT_INVALID, {
            "schema_version": SCHEMA_VERSION,
            "valid": False,
            "checked_findings": len(findings),
            "checked_citations": checked_citations,
            "errors": errors,
        }

    if emit_sarif:
        return EXIT_OK, _build_sarif(findings, include_rejected=include_rejected)

    return EXIT_OK, {
        "schema_version": SCHEMA_VERSION,
        "valid": True,
        "checked_findings": len(findings),
        "checked_citations": checked_citations,
        "errors": [],
    }


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def _positive_int(raw: str) -> int:
    try:
        val = int(raw, 10)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected integer >= 1, got {raw!r}") from exc
    if val < 1:
        raise argparse.ArgumentTypeError(f"expected integer >= 1, got {raw!r}")
    return val


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p_deps = sub.add_parser("deps", help="Offline lockfile/manifest inventory and untrusted-parser hits")
    p_deps.add_argument("--repo", required=True, help="Target repository directory")

    p_seeds = sub.add_parser("seeds", help="Mechanical audit leads (history, stated invariants, route outliers)")
    p_seeds.add_argument("--repo", required=True, help="Target repository directory")
    p_seeds.add_argument("--max-commits", type=_positive_int, default=200, help="Max commits to inspect (default: 200)")

    p_diff = sub.add_parser("diff-packet", help="Deterministic range diff packet with secret and base-TM guards")
    p_diff.add_argument("--repo", required=True, help="Target git repository directory")
    p_diff.add_argument("--base", required=True, help="Base git ref")
    p_diff.add_argument("--head", default="HEAD", help="Head git ref (default: HEAD)")
    p_diff.add_argument("--max-bytes", type=_positive_int, default=200000, help="Max total diff bytes (default: 200000)")
    p_diff.add_argument("--include-tests", action="store_true", help="Include test files in diff output")
    p_diff.add_argument("--allow-truncate", action="store_true", help="Exit 0 instead of 4 when diff output is truncated")

    p_cite = sub.add_parser("verify-citations", help="Verify finding citations against repo and optionally emit SARIF 2.1.0")
    p_cite.add_argument("--repo", required=True, help="Target repository directory")
    p_cite.add_argument("--findings", required=True, help="Path to findings JSON array")
    p_cite.add_argument("--sarif", action="store_true", help="Emit SARIF 2.1.0 JSON when valid")
    p_cite.add_argument("--include-rejected", action="store_true", help="Include rejected findings in SARIF output")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        repo_root = _validate_repo_dir(args.repo)
        if args.command == "deps":
            payload = run_deps(repo_root)
            code = EXIT_OK
        elif args.command == "seeds":
            payload = run_seeds(repo_root, args.max_commits)
            code = EXIT_OK
        elif args.command == "diff-packet":
            code, payload = run_diff_packet(
                repo_root=repo_root,
                base_ref=args.base,
                head_ref=args.head,
                max_bytes=args.max_bytes,
                include_tests=args.include_tests,
                allow_truncate=args.allow_truncate,
            )
        elif args.command == "verify-citations":
            code, payload = run_verify_citations(
                repo_root=repo_root,
                findings_path=args.findings,
                emit_sarif=args.sarif,
                include_rejected=args.include_rejected,
            )
        else:
            raise HelperInputError(f"unknown subcommand: {args.command}")
    except HelperInputError as exc:
        print(json.dumps({"schema_version": SCHEMA_VERSION, "error": str(exc)}, indent=2), file=sys.stderr)
        return EXIT_BAD_INPUT

    print(json.dumps(payload, indent=2, sort_keys=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
