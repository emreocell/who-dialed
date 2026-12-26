import hashlib
import json
from urllib.error import HTTPError

import pytest

from who_dialed import registry


def digest(body):
    return "sha256:" + hashlib.sha256(body).hexdigest()


CONFIG = b'{"created":"2025-12-16T01:02:03Z","config":{"Labels":{"org.opencontainers.image.version":"12.3.1"}}}'
MANIFEST = json.dumps({"schemaVersion": 2, "config": {"digest": digest(CONFIG)}}).encode()
INDEX = json.dumps({"manifests": [
    {"platform": {"architecture": "unknown", "os": "unknown"}},
    {"platform": {"architecture": "amd64", "os": "linux"}, "digest": digest(MANIFEST)},
]}).encode()


@pytest.mark.parametrize(("ref", "repo", "realm", "service"), [
    ("alpine", "registry-1.docker.io/v2/library/alpine", "auth.docker.io/token", "registry.docker.io"),
    ("ghcr.io/org/app:latest", "ghcr.io/v2/org/app", "ghcr.io/token", "ghcr.io"),
    ("lscr.io/linuxserver/plex", "lscr.io/v2/linuxserver/plex", "ghcr.io/token", "ghcr.io"),
    ("codeberg.org/forgejo/forgejo", "codeberg.org/v2/forgejo/forgejo", "codeberg.org/v2/token", "container_registry"),
    ("quay.io/prometheus/prometheus", "quay.io/v2/prometheus/prometheus", "", ""),
])
def test_resolve(monkeypatch, ref, repo, realm, service):
    calls = []

    def get(url, token=""):
        calls.append(url)
        if url.startswith("https://" + realm + "?"):
            assert not token and "service=" + service in url and "pull" in url
            return b'{"access_token":"anonymous"}'
        assert url.startswith("https://" + repo + "/")
        if realm and not token:
            challenge = f'Bearer realm="https://{realm}",service="{service}",scope="*"'
            raise HTTPError(url, 401, "", {"WWW-Authenticate": challenge}, None)
        assert token == ("anonymous" if realm else "")
        return {"manifests/latest": INDEX, "manifests/" + digest(MANIFEST): MANIFEST,
                "blobs/" + digest(CONFIG): CONFIG}[url.split(repo + "/")[1]]

    monkeypatch.setattr(registry, "_get", get)
    assert registry.resolve(ref, "amd64") == {
        "version": "12.3.1", "digest": digest(INDEX), "released": "2025-12-16",
    }
    assert len(calls) == (5 if realm else 3)


@pytest.mark.parametrize("reply", [b'[]', b'{}', b'{"config":{"digest":"../../"}}', b'not json', INDEX])
def test_reject_bad_manifest_or_missing_arch(monkeypatch, reply):
    monkeypatch.setattr(registry, "_get", lambda *args: reply)
    with pytest.raises(ValueError):
        registry.resolve("redis", "arm64")


def test_no_untrusted_token_server(monkeypatch):
    def get(url, token=""):
        assert url.startswith("https://ghcr.io/")
        raise HTTPError(url, 401, "", {"WWW-Authenticate": 'Bearer realm="https://evil.org/token"'}, None)

    monkeypatch.setattr(registry, "_get", get)
    with pytest.raises(ValueError):
        registry.resolve("ghcr.io/org/app")


def test_version_fallbacks():
    assert registry.metadata({}, "1.2", digest(CONFIG))["version"] == "1.2"
    assert registry.metadata({}, "latest", digest(CONFIG))["version"] == digest(CONFIG)[7:19]
    with pytest.raises(ValueError):
        registry.metadata({"org.opencontainers.image.version": "../bad"}, "latest", digest(CONFIG))


@pytest.mark.parametrize(("label", "tag", "expected"), [
    ("24.10", "1.23.6", "1.23.6"),  # the Ubuntu release of the base image
    ("2.8", "2.8.0", "2.8.0"),
    ("v3.2.4", "3.2.4", "v3.2.4"),
    ("3.2.4-ls7", "3.2.4", "3.2.4-ls7"),
    ("18.7", "18", "18.7"),
    ("25.0.5.1_2-jre-alpine-3.24", "2.44.0-alpine", "2.44.0-alpine"),  # the Java release of the base image
    ("24.04", "latest", digest(CONFIG)[7:19]),
    ("2", "2", "2-" + digest(CONFIG)[7:19]),  # the same label for years
    ("261223", "latest", "261223"),
    ("b1aad4be89f27701400946460578f998db486d6e", "latest", digest(CONFIG)[7:19]),  # a commit
])
def test_an_exact_tag_beats_a_vague_label(label, tag, expected):
    assert registry.metadata({"org.opencontainers.image.version": label}, tag, digest(CONFIG))["version"] == expected


def test_a_release_is_as_old_as_its_last_layer():
    """The label with the date can come from the base image."""
    label = {"org.opencontainers.image.created": "2026-11-17T16:23:26+00:00"}
    assert registry.metadata(label, "1", digest(CONFIG), "2026-12-23T11:29:09.2Z")["released"] == "2026-12-23"
    assert registry.metadata(label, "1", digest(CONFIG), "1970-01-01T00:00:00Z")["released"] == "2026-11-17"
    assert registry.metadata(label, "1", digest(CONFIG))["released"] == "2026-11-17"


@pytest.mark.parametrize(("label", "created", "released"), [
    ("20261211T101500Z", "2026-12-11T10:16:00Z", "2026-12-11"),
    ("$(date)", "2026-12-11T10:16:00Z", "2026-12-11"), ("yesterday", "", ""), (7, "2026-12-11", "2026-12-11"),
])
def test_a_date_that_is_none_is_left_out(label, created, released):
    found = registry.metadata({"org.opencontainers.image.created": label}, "1", digest(CONFIG), created)
    assert found["released"] == released


def test_quay_unlabelled_digest(monkeypatch):
    config = b'{"created":"2026-12-11T00:00:00Z","config":{}}'
    manifest = json.dumps({"config": {"digest": digest(config)}}).encode()
    tags = [{"name": tag, "manifest_digest": digest(manifest)} for tag in ["latest", "v3", "v3.17.0"]]

    def get(url, token=""):
        if "/api/v1/" in url:
            return json.dumps({"tags": tags}).encode()
        return manifest if "/manifests/" in url else config

    monkeypatch.setattr(registry, "_get", get)
    assert registry.resolve("quay.io/prometheus/prometheus")["version"] == "v3.17.0"


def test_docker_hub_unlabelled_digest(monkeypatch):
    """Many images carry no version label. The tag list tells which numbered tag is the same image."""
    config = b'{"created":"2026-12-21T00:00:00Z","config":{}}'
    manifest = json.dumps({"config": {"digest": digest(config)}}).encode()
    names = {"latest": manifest, "13": manifest, "13.4": manifest, "13.4.1": manifest, "13.4.1-ubuntu": manifest,
             "main-1234": manifest, "13.5.0": b"another", "../x1.2": manifest}

    def get(url, token=""):
        if url.startswith("https://hub.docker.com/"):
            assert url.startswith("https://hub.docker.com/v2/repositories/grafana/grafana/tags?")
            return json.dumps({"results": [{"name": n, "digest": digest(body)} for n, body in names.items()]}).encode()
        return manifest if "/manifests/" in url else config

    monkeypatch.setattr(registry, "_get", get)
    assert registry.resolve("grafana/grafana")["version"] == "13.4.1"
    assert registry.resolve("grafana/grafana:13")["version"] == "13.4.1", "13 is a moving tag too"
    assert registry.resolve("grafana/grafana:13.4.1")["version"] == "13.4.1"
    names = {"latest": manifest, "2024.10.22-7ca5933": manifest}
    assert registry.resolve("grafana/grafana")["version"] == "2024.10.22-7ca5933"
    names = {"latest": manifest}
    assert registry.resolve("grafana/grafana")["version"] == digest(manifest)[7:19]


@pytest.mark.parametrize(("label", "tags", "expected"), [
    ("24.04", ["latest", "0.9.2"], "0.9.2"),  # inherited from an Ubuntu base image
    ("2", ["2", "2.10", "2.10.3"], "2.10.3"),
    ("26.10", ["latest", "ubuntu", "261223"], "261223"),
    ("26.10", ["latest"], None),
    ("4.1.0", ["latest", "9.9.9"], "4.1.0"),
])
def test_label_that_does_not_name_a_release(monkeypatch, label, tags, expected):
    config = json.dumps({"config": {"Labels": {"org.opencontainers.image.version": label}}}).encode()
    manifest = json.dumps({"config": {"digest": digest(config)}}).encode()

    def get(url, token=""):
        if url.startswith("https://hub.docker.com/"):
            return json.dumps({"results": [{"name": tag, "digest": digest(manifest)} for tag in tags]}).encode()
        return manifest if "/manifests/" in url else config

    monkeypatch.setattr(registry, "_get", get)
    assert registry.resolve("org/app")["version"] == (expected or digest(manifest)[7:19])


def test_bad_digest_cannot_be_a_tag(monkeypatch):
    monkeypatch.setattr(registry, "_get", lambda *args: b'{"config":{"digest":"latest"}}')
    with pytest.raises(ValueError):
        registry.resolve("alpine")


def test_redirect_and_token_safety():
    request = registry.Request("https://ghcr.io/v2/org/app/blobs/some")
    request.add_unredirected_header("Authorization", "Bearer anonymous")
    redirect = registry._Redirect().redirect_request
    result = redirect(request, None, 307, "", {}, "https://pkg-containers.githubusercontent.com/data")
    assert not result.has_header("Authorization")
    with pytest.raises(ValueError):
        redirect(request, None, 302, "", {}, "http://127.0.0.1/local")


def test_mismatched_digest(monkeypatch):
    monkeypatch.setattr(registry, "_get", lambda *_: MANIFEST)
    with pytest.raises(ValueError, match="does not match"):
        registry.resolve("redis@sha256:" + "f" * 64)


@pytest.mark.parametrize("ref", ["example.invalid/foo", "https://ghcr.io/a", "--privileged", "../x", "a@bad"])
def test_bad_ref_never_requested(monkeypatch, ref):
    monkeypatch.setattr(registry, "_get", lambda *_: pytest.fail("unexpected network request"))
    with pytest.raises(ValueError):
        registry.resolve(ref)


def test_current_digest_asks_without_downloading(monkeypatch):
    """Docker Hub counts every manifest download against a small anonymous limit, but not a HEAD request."""
    monkeypatch.setattr(registry, "_get", lambda url, token="": b'{"token":"anonymous"}'
                        if url.startswith("https://auth.docker.io/token?") else pytest.fail("counted request"))

    def head(url, token=""):
        assert url == "https://registry-1.docker.io/v2/library/redis/manifests/8"
        if not token:
            challenge = 'Bearer realm="https://auth.docker.io/token",service="registry.docker.io"'
            raise HTTPError(url, 401, "", {"WWW-Authenticate": challenge}, None)
        return digest(INDEX)

    monkeypatch.setattr(registry, "_head", head)
    assert registry.current_digest("redis:8") == digest(INDEX)
    assert registry.current_digest("redis@" + digest(CONFIG)) == digest(CONFIG)
    monkeypatch.setattr(registry, "_head", lambda *_: "latest")
    with pytest.raises(ValueError):
        registry.current_digest("redis:8")


def test_rate_limit_says_what_to_do(monkeypatch):
    def limited(url, token=""):
        raise HTTPError(url, 429, "Too Many Requests", {}, None)

    monkeypatch.setattr(registry, "_get", limited)
    with pytest.raises(ValueError, match="Try again in a few hours"):
        registry.resolve("redis:8")
