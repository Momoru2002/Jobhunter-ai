"""Utilitas normalisasi teks, skill, dan URL."""

from __future__ import annotations

import html
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_TRACKING = {"gh_src", "gh_jid", "utm_source", "utm_medium", "utm_campaign", "utm_term",
             "utm_content", "ref", "refid", "source", "src", "fbclid", "gclid"}

# Alias skill umum agar "JS" == "JavaScript". Sengaja kecil dan eksplisit.
SKILL_ALIASES = {
    "js": "javascript", "ts": "typescript", "py": "python", "postgres": "postgresql",
    "k8s": "kubernetes", "node": "node.js", "nodejs": "node.js", "reactjs": "react",
    "golang": "go", "ml": "machine learning", "nlp": "natural language processing",
    "ci/cd": "cicd", "aws": "aws", "gcp": "gcp",
}


def strip_html(text: str) -> str:
    text = html.unescape(text or "")
    text = _TAG_RE.sub(" ", html.unescape(text))
    return _WS_RE.sub(" ", text).strip()


def normalize_text(text: str) -> str:
    """Lowercase, tanpa aksen, tanpa tanda baca berlebih. Untuk perbandingan, bukan tampilan."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^\w\s+#./-]", " ", text)
    return _WS_RE.sub(" ", text).strip()


def normalize_skill(skill: str) -> str:
    s = normalize_text(skill).strip(" .-/")
    return SKILL_ALIASES.get(s, s)


def canonical_url(url: str) -> str:
    """Buang fragment, parameter pelacak, dan trailing slash agar URL sama terdeteksi."""
    if not url:
        return ""
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query) if k.lower() not in _TRACKING]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(sorted(query)), ""))


def extract_skills(text: str, vocabulary: set[str]) -> list[str]:
    """Cari skill dari ``vocabulary`` (sudah ternormalisasi) di dalam teks bebas."""
    haystack = f" {normalize_text(text)} "
    found = []
    for skill in sorted(vocabulary):
        pattern = r"(?<![\w+#])" + re.escape(skill) + r"(?![\w+#])"
        if re.search(pattern, haystack):
            found.append(skill)
    return found
