from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_ENDPOINT = "https://huggingface.co"
SMALL_FILE_BYTES = 64 * 1024 * 1024  # 64 MB: config/tokenizer files download first

_RESERVED_FIRST_SEGMENTS = {
    "api",
    "docs",
    "spaces",
    "models",
    "settings",
    "blog",
    "pricing",
    "organizations",
    "collections",
    "papers",
    "learn",
    "join",
    "login",
    "logout",
    "posts",
    "chat",
    "enterprise",
    "tasks",
    "search",
    "new",
    "new-dataset",
    "new-space",
    "new-collection",
    "notifications",
    "inference-endpoints",
    "welcome",
    "terms-of-service",
    "privacy",
    "changelog",
    "hub",
    "oauth",
    "billing",
    "storage",
    "subscribe",
    "status",
    "upload",
    "inference",
    "mcp",
    "deploy",
}

_PART_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")


def _valid_part(s: str) -> bool:
    return bool(s) and ".." not in s and bool(_PART_RE.match(s))


def parse_hf_input(raw: str, endpoint: str = DEFAULT_ENDPOINT) -> dict[str, Any] | None:
    """
    Parses a Hugging Face URL or `hf:owner/repo` shorthand.
    Returns:
      - {"type": "repo", "kind": "model"|"dataset", "owner": ..., "repo": ..., "id": "owner/repo", "revision": "main"}
      - {"type": "file", "url": "https://huggingface.co/.../resolve/..."}
      - None if not a Hugging Face link/reference
    """
    text = (raw or "").strip()
    if not text:
        return None

    low = text.lower()
    if low.startswith("hf:"):
        body = text[3:].strip().strip("/")
        kind = "model"
        if body.lower().startswith("datasets/"):
            kind = "dataset"
            body = body[len("datasets/") :]
        parts = body.split("/")
        if len(parts) >= 2 and _valid_part(parts[0]) and _valid_part(parts[1]):
            return {
                "type": "repo",
                "kind": kind,
                "owner": parts[0],
                "repo": parts[1],
                "id": f"{parts[0]}/{parts[1]}",
                "revision": "main",
            }
        return None

    if not low.startswith(("http://", "https://")):
        return None

    parsed = urllib.parse.urlparse(text)
    host = (parsed.hostname or "").lower()
    if host not in ("huggingface.co", "www.huggingface.co", "hf.co", "hf-mirror.com"):
        return None

    segs = [s for s in parsed.path.split("/") if s]
    if not segs:
        return None

    kind = "model"
    idx = 0
    if segs[0].lower() == "datasets":
        kind = "dataset"
        idx = 1
    elif segs[0].lower() in _RESERVED_FIRST_SEGMENTS:
        return None

    if len(segs) < idx + 2:
        return None

    owner, repo = segs[idx], segs[idx + 1]
    if not _valid_part(owner) or not _valid_part(repo):
        return None

    base = endpoint.rstrip("/")
    rest = segs[idx + 2 :]
    if len(rest) >= 3 and rest[0] in ("blob", "resolve"):
        revision = rest[1]
        filepath = "/".join(rest[2:])
        prefix = "datasets/" if kind == "dataset" else ""
        return {
            "type": "file",
            "url": f"{base}/{prefix}{owner}/{repo}/resolve/{revision}/{filepath}",
        }

    revision = "main"
    if len(rest) >= 2 and rest[0] == "tree":
        revision = rest[1]

    return {
        "type": "repo",
        "kind": kind,
        "owner": owner,
        "repo": repo,
        "id": f"{owner}/{repo}",
        "revision": revision,
    }


def _is_recommended_file(name: str, gguf_names: list[str], default_gguf: str | None) -> bool:
    low = name.lower()
    base = low.rsplit("/", 1)[-1]
    if base in ("config.json", "generation_config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "vocab.json", "merges.txt"):
        return True
    if low.endswith(".gguf"):
        return name == default_gguf if default_gguf else True
    if low.endswith(".safetensors"):
        return not gguf_names
    return False


def inspect_hf_repo(
    owner: str,
    repo: str,
    kind: str = "model",
    revision: str = "main",
    token: str = "",
    endpoint: str = DEFAULT_ENDPOINT,
    timeout: float = 12.0,
) -> dict[str, Any]:
    """Queries the Hugging Face Hub REST API and returns downloadable files with sizes and SHA-256."""
    api_kind = "datasets" if kind == "dataset" else "models"
    prefix = "datasets/" if kind == "dataset" else ""
    base = endpoint.rstrip("/")
    api_url = f"{base}/api/{api_kind}/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}?blobs=true"

    req = urllib.request.Request(api_url, headers={"User-Agent": "Muta/2.0"})
    if token.strip():
        req.add_header("Authorization", f"Bearer {token.strip()}")

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise RuntimeError("Bu model gizli veya erişim izni istiyor. Ayarlar'dan Hugging Face jetonu ekleyin.") from exc
        if exc.code == 404:
            raise RuntimeError(f"Hugging Face deposu bulunamadı: {owner}/{repo}") from exc
        raise RuntimeError(f"Hugging Face API hatası ({exc.code}).") from exc
    except Exception as exc:
        raise RuntimeError(f"Hugging Face bağlantısı kurulamadı: {exc}") from exc

    siblings = data.get("siblings") or []
    gguf_names = [s.get("rfilename", "") for s in siblings if str(s.get("rfilename", "")).lower().endswith(".gguf")]
    default_gguf: str | None = None
    if gguf_names:
        q4 = [n for n in gguf_names if "q4_k_m" in n.lower()]
        default_gguf = q4[0] if q4 else gguf_names[0]

    files: list[dict[str, Any]] = []
    for s in siblings:
        rf = str(s.get("rfilename") or "").strip()
        if not rf:
            continue
        lfs = s.get("lfs") if isinstance(s.get("lfs"), dict) else {}
        size = int(lfs.get("size") or s.get("size") or 0)
        sha256 = str(lfs.get("oid") or lfs.get("sha256") or "")
        quoted_path = "/".join(urllib.parse.quote(part) for part in rf.split("/"))
        dl_url = f"{base}/{prefix}{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}/resolve/{urllib.parse.quote(revision)}/{quoted_path}"
        files.append(
            {
                "name": rf,
                "size": size,
                "sha256": sha256,
                "url": dl_url,
                "recommended": _is_recommended_file(rf, gguf_names, default_gguf),
                "selected": _is_recommended_file(rf, gguf_names, default_gguf),
            }
        )

    # Small config/tokenizer files first, then larger weights
    files.sort(key=lambda f: (0 if (0 < f["size"] <= SMALL_FILE_BYTES) else 1, f["name"].lower()))

    return {
        "id": f"{owner}/{repo}",
        "owner": owner,
        "repo": repo,
        "kind": kind,
        "revision": revision,
        "subfolder": f"{owner}__{repo}",
        "totalFiles": len(files),
        "files": files,
    }
