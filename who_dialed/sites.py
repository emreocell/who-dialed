import re
from functools import cache
from ipaddress import ip_address
from pathlib import Path


def hostname(value):
    if not value or len(value) > 254:
        return ""
    try:
        name = value.removesuffix(".").encode("idna").decode("ascii").lower()
    except UnicodeError:
        return ""
    if len(name) <= 253 and all(re.fullmatch(r"[a-z0-9_-]{1,63}", label) for label in name.split(".")):
        return name
    return ""


@cache
def _rules():
    lines = Path(__file__).with_name("public_suffix_list.dat").read_text(encoding="utf-8").splitlines()
    return {line.encode("idna").decode("ascii").lower() for line in lines if line and not line.startswith("//")}


def site(host):
    if len(host) > 254:
        return ""
    try:
        return str(ip_address(host))
    except ValueError:
        pass
    name = hostname(host)
    if not name:
        return ""
    rules = _rules()
    labels = name.split(".")
    for i in range(len(labels) - 1):
        suffix = ".".join(labels[i:])
        if "!" + suffix in rules:
            return suffix
        if suffix in rules or "*." + ".".join(labels[i + 1:]) in rules:
            return ".".join(labels[max(i - 1, 0):])
    return ".".join(labels[-2:])
