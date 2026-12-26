"""Resolve public image metadata. Fetch manifests and the config only."""

import hashlib
import json
import platform
import re
from datetime import date
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

REGISTRIES = {
    "docker.io": ("registry-1.docker.io", "auth.docker.io/token"),
    "ghcr.io": ("ghcr.io", "ghcr.io/token"),
    "lscr.io": ("lscr.io", "ghcr.io/token"),
    "quay.io": ("quay.io", "quay.io/v2/auth"),
    "codeberg.org": ("codeberg.org", "codeberg.org/v2/token"),
}
ACCEPT = (
    "application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, "
    "application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.docker.distribution.manifest.v2+json"
)
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
EXACT = re.compile(r"\d+\.\d+\.\d+")
INEXACT = re.compile(r"\d{1,5}|\d\d\.(04|10)")  # a major version alone, or the release of an Ubuntu base image
MAX_REPLY = 4 * 1024 * 1024


def component(value):
    if (not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_+-][A-Za-z0-9._+-]{0,126}", value)
            or value.endswith(".") or re.fullmatch(r"(?i:con|prn|aux|nul|com\d|lpt\d)", value.partition(".")[0])):
        raise ValueError("Unsafe image name or version. Use letters, numbers, dots, +, - or _.")
    return value


def split_ref(ref):
    if not isinstance(ref, str) or len(ref) > 512:
        raise ValueError("Invalid image reference")
    repo, _, digest = ref.partition("@")
    if "@" in ref and not DIGEST.fullmatch(digest):
        raise ValueError("Expected an image digest starting with sha256:")
    tag = ""
    if ":" in repo.split("/")[-1]:
        repo, tag = repo.rsplit(":", 1)
        if not re.fullmatch(r"[\w][\w.-]{0,127}", tag, re.ASCII):
            raise ValueError("Invalid image tag")
    if not re.fullmatch(r"(?:[a-z0-9][a-z0-9.-]*:\d{1,5}/)?[a-z0-9][a-z0-9._-]*(?:/[a-z0-9][a-z0-9._-]*)*", repo):
        raise ValueError("Invalid image reference. Use repository/image:tag.")
    return repo, tag or "latest", digest


def metadata_version(labels):
    label = labels.get("org.opencontainers.image.version") or labels.get("version")
    commit = isinstance(label, str) and re.fullmatch(r"[0-9a-f]{40}", label)
    return "" if commit or label in ("latest", "stable", "main", "master", "edge", "nightly") else label


def _day(when):
    try:
        return date.fromisoformat(when[:10]).isoformat() if re.match(r"\d{4}-\d\d-\d\d", when, re.ASCII) else ""
    except (TypeError, ValueError):
        return ""


def metadata(labels, tag, digest, created=""):
    label, exact, short = metadata_version(labels), EXACT.search(tag), digest[7:19]
    if exact and exact[0] not in str(label):
        label = tag
    if not label:
        label = tag if re.search(r"\d", tag) else short
    if INEXACT.fullmatch(str(label)):  # stays the same from release to release
        label = f"{label}-{short}" if label == tag else short
    # The label can come from the base image or hold something else, and some builds set the other date to 1970.
    released = max(map(_day, (labels.get("org.opencontainers.image.created"), created)))
    return {"version": component(label), "digest": digest, "released": released}


class _Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (len(newurl) > 8192 or target.scheme != "https" or target.port not in (None, 443)
                or target.username or not (target.hostname or "").endswith((
                    ".docker.com", ".cloudflarestorage.com", ".githubusercontent.com", ".quay.io",
                    ".codeberg.org", ".amazonaws.com", ".cloudfront.net",
                ))):
            raise ValueError("Unexpected registry redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url, token=""):
    request = Request(url, headers={"Accept": ACCEPT if "/manifests/" in url else "*/*"})
    if token:
        request.add_unredirected_header("Authorization", "Bearer " + token)
    with build_opener(_Redirect).open(request, timeout=20) as reply:
        data = reply.read(MAX_REPLY + 1)
    if len(data) > MAX_REPLY:
        raise ValueError("Registry response is too large")
    return data


def _head(url, token=""):
    request = Request(url, headers={"Accept": ACCEPT}, method="HEAD")
    if token:
        request.add_unredirected_header("Authorization", "Bearer " + token)
    with build_opener(_Redirect).open(request, timeout=20) as reply:
        return reply.headers.get("Docker-Content-Digest", "")


class RegistryError(ValueError):
    """The registry sent invalid metadata."""


def _object(value):
    if not isinstance(value, dict):
        raise RegistryError("Invalid registry object")
    return value


def _json(body):
    try:
        return _object(json.loads(body))
    except RecursionError as exc:
        raise ValueError("Registry response is too deeply nested") from exc


def _token(challenge, realm, repo):
    fields = dict(re.findall(r'(\w+)="([^"]*)"', challenge[:4096]))
    if not challenge.lower().startswith("bearer ") or fields.get("realm") != "https://" + realm:
        raise ValueError("Unexpected registry authentication server")
    query = urlencode({"service": fields.get("service", ""), "scope": f"repository:{repo}:pull"})
    reply = _json(_get(f"https://{realm}?{query}"))
    token = reply.get("token") or reply.get("access_token")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9._~+/=-]{1,16384}", token):
        raise ValueError("Invalid registry token")
    return token


def _authorised(call, url, realm, path, token=""):
    """The reply, and the anonymous token that the registry wanted for it."""
    try:
        try:
            return call(url, token), token
        except HTTPError as error:
            if token or error.code != 401:
                raise
            token = _token(error.headers.get("WWW-Authenticate", ""), realm, path)
            return call(url, token), token
    except HTTPError as error:
        if error.code == 429:
            raise RegistryError("The registry limits anonymous requests. Try again in a few hours.") from error
        raise


def _locate(repo):
    host, sep, path = repo.partition("/")
    if not sep or ("." not in host and ":" not in host and host != "localhost"):
        host, path = "docker.io", repo
    if host not in REGISTRIES:
        raise ValueError("Unsupported public registry")
    if host == "docker.io" and "/" not in path:
        path = "library/" + path
    registry, realm = REGISTRIES[host]
    return host, path, realm, f"https://{registry}/v2/{path}"


def current_digest(ref):
    """What a tag points to now. Docker Hub does not count this request against its download limit."""
    repo, tag, pinned = split_ref(ref)
    if pinned:
        return pinned
    _, path, realm, base = _locate(repo)
    digest, _ = _authorised(_head, f"{base}/manifests/{tag}", realm, path)
    if not DIGEST.fullmatch(digest):
        raise RegistryError("The registry did not name the digest of the tag.")
    return digest


def _numbered_tag(host, path, digest):
    """The most exact version tag of the same image, for images without a version label."""
    lists = {
        "docker.io": (f"https://hub.docker.com/v2/repositories/{path}/tags?page_size=100&ordering=last_updated&page=",
                      "results", "digest"),
        "quay.io": (f"https://quay.io/api/v1/repository/{path}/tag/?onlyActiveTags=true&limit=100&page=",
                    "tags", "manifest_digest"),
    }
    if host not in lists:
        return ""
    url, key, field = lists[host]
    for page in range(1, 6):
        entries = [_object(entry) for entry in _json(_get(f"{url}{page}")).get(key) or []]
        names = [entry.get("name") for entry in entries if entry.get(field) == digest]
        found = [name for name in names if isinstance(name, str) and len(name) < 64
                 and re.fullmatch(r"v?\d+(\.\d+)+(-[\w.]+)?|\d{6,8}", name, re.ASCII)]
        if found:
            return min(found, key=lambda name: ("-" in name, -name.count("."), name))
        if len(entries) < 100:
            break
    return ""


def resolve(ref, arch=None):
    repo, tag, pinned = split_ref(ref)
    host, path, realm, base = _locate(repo)
    token = ""

    def fetch(kind, key, *, by_tag=False):
        nonlocal token
        if not by_tag and (not isinstance(key, str) or not DIGEST.fullmatch(key)):
            raise ValueError("Invalid registry digest")
        body, token = _authorised(_get, f"{base}/{kind}/{key}", realm, path, token)
        digest = "sha256:" + hashlib.sha256(body).hexdigest()
        if not by_tag and key != digest:
            raise ValueError("Registry content does not match its digest")
        return _json(body), digest

    manifest, digest = fetch("manifests", pinned or tag, by_tag=not pinned)
    annotations = _object(manifest.get("annotations", {})).copy()
    if "manifests" in manifest:
        machine = platform.machine().lower()
        arch = arch or {"x86_64": "amd64", "aarch64": "arm64"}.get(machine, machine)
        entries = manifest["manifests"]
        if not isinstance(entries, list):
            raise ValueError("Invalid manifest list")
        for item in entries:
            system = _object(_object(item).get("platform", {}))
            if system.get("os") == "linux" and system.get("architecture") == arch:
                manifest, _ = fetch("manifests", item.get("digest"))
                break
        else:
            raise ValueError(f"No Linux image for {arch}")
    annotations.update(_object(manifest.get("annotations", {})))
    config, _ = fetch("blobs", _object(manifest.get("config")).get("digest"))
    labels = _object(config.get("config") or {}).get("Labels")
    annotations.update(_object(labels or {}))
    label = metadata_version(annotations)
    if (not label or INEXACT.fullmatch(str(label))) and not EXACT.search(tag):
        found = _numbered_tag(host, path, digest)
        if found:
            annotations["org.opencontainers.image.version"] = found
    return metadata(annotations, tag, digest, config.get("created"))
