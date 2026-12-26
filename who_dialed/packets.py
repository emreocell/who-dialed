from collections import Counter
from ipaddress import IPv4Address

from .sites import hostname, site

DNS = "1.1.1.1"
FIELDS = (
    "frame.time_epoch", "ip.dst", "udp.dstport", "tcp.dstport", "dns.flags.response",
    "dns.qry.name", "dns.a", "tls.handshake.extensions_server_name", "http.host",
    "http.request.method", "http.request.uri", "tcp.len", "tcp.stream", "udp.stream",
)


def clean(text, limit=400):
    return "".join(c for c in str(text)[:limit] if c.isprintable())


def _address(value):
    try:
        return str(IPv4Address(value))
    except ValueError:
        return ""


def _outgoing(lines, started, asked, looked_up):
    """(second, target, port, the name in the packet and its source, the name from DNS, connection, length, request)"""
    names = {}
    for line in lines:
        if len(line) > 16384:
            continue
        cells = line.rstrip("\r\n").split("\t")
        if len(cells) > len(FIELDS):
            continue
        epoch, target, udp, tcp, response, query, answers, sni, host, method, uri, length, tcp_stream, udp_stream = (
            cells + [""] * (len(FIELDS) - len(cells))
        )
        try:
            moment = float(epoch[:32]) - started
        except ValueError:
            continue
        if not 0 <= moment <= 2**31:  # before the start a companion may have spoken
            continue
        port = (udp or tcp).partition(",")[0]
        if query:
            question = hostname(query.partition(",")[0])
            looked_up.add(question)
            if response.lower().startswith(("true", "1")):
                for answer in answers.split(","):
                    if question and (address := _address(answer)):
                        names[address] = question
                continue
            if question and not question.endswith(".arpa"):
                asked[question] += 1
        if not (0 < len(port) <= 5 and port.isascii() and port.isdigit() and 0 < int(port) <= 65535):
            continue
        if (target, port) == (DNS, "53") or not _address(target):
            continue
        if own := hostname(sni.partition(",")[0]):
            how = "tls"
        else:
            own, how = hostname(host.partition(",")[0].partition(":")[0]), "http"
        stream = udp_stream if udp else tcp_stream
        yield (round(moment), target, ("udp/" if udp else "tcp/") + port, (own, how), names.get(target),
               (bool(udp), stream) if stream else None, length.partition(",")[0], method and f"{method} {uri}")


def summarise(lines, started):
    contacts, asked, looked_up, greetings, resolved = {}, Counter(), set(), {}, {}
    packets = list(_outgoing(lines, started, asked, looked_up))
    for _, _, _, greeting, name, stream, _, _ in packets:
        if stream and greeting[0]:
            greetings.setdefault(stream, greeting)
        if stream and name:
            resolved.setdefault(stream, name)
    for moment, target, port, greeting, name, stream, size, request in packets:
        # Several names can share an address, so the greeting names its whole connection and DNS is the second choice.
        name = resolved.get(stream, name)
        own, how = greeting if greeting[0] else greetings.get(stream, greeting)
        if own and how == "tls" and name and own not in looked_up:
            own = ""  # a cover: tunnels and encrypted greetings show another name than the one that was looked up
        name, how = (own, how) if own else (name, "dns") if name else (target, "address")

        entry = contacts.setdefault(name, {
            "first_s": moment, "ports": set(), "named_by": set(),
            "answered": None, "packets": 0, "requests": set(),
        })
        entry["ports"].add(port)
        entry["named_by"].add(how)
        entry["packets"] += 1
        if port.startswith("tcp/"):
            entry["answered"] = entry["answered"] or (len(size) <= 5 and size.isdecimal() and int(size) > 0)
        if request and len(entry["requests"]) < 20:
            entry["requests"].add(clean(request, 200))

    sites = {}
    for name in sorted(contacts, key=lambda n: (contacts[n]["first_s"], n)):
        entry = contacts[name]
        for key in ("ports", "named_by", "requests"):
            entry[key] = sorted(entry[key])
        sites.setdefault(site(name), {})[name] = entry
    return {"sites": sites, "asked_only": {n: asked[n] for n in sorted(asked.keys() - contacts.keys())}}
