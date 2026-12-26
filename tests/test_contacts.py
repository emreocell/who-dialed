import pytest

from who_dialed.packets import summarise
from who_dialed.sites import site


@pytest.mark.parametrize(("host", "expected"), [
    ("A.b.Example.CO.UK.", "example.co.uk"), ("fra2.mirror.jellyfin.org", "jellyfin.org"),
    ("a.user.github.io", "user.github.io"), ("x.b.c.ck", "b.c.ck"), ("a.www.ck", "www.ck"),
    ("www.city.kawasaki.jp", "city.kawasaki.jp"), ("a.b.unknown-suffix", "b.unknown-suffix"),
    ("8.8.4.4", "8.8.4.4"), ("2001:db8::1", "2001:db8::1"), ("localhost", "localhost"),
    ("co.uk", "co.uk"), ("a.b.\u516c\u53f8.cn", "b.xn--55qx5d.cn"),
])
def test_site(host, expected):
    assert site(host) == expected


def row(t, dst="5.5.5.5", udp="", tcp="", response="", query="", answers="", sni="", host="",
        method="", uri="", length="", stream=""):
    streams = ("", stream) if udp else (stream, "")
    return "\t".join(map(str, (t, dst, udp, tcp, response, query, answers, sni, host, method, uri, length, *streams)))


def test_contacts():
    result = summarise([
        row(101, "1.1.1.1", udp=53, query="cdn.example.org."), row(101, "1.1.1.1", udp=53, query="stats.example.org"),
        row(102, response="True", query="CDN.example.org", answers="5.5.5.5,6.6.6.6"),
        row(103, tcp=443, length=0),
        row(104, "6.6.6.6", tcp=443, sni="Stats.Example.org", host="ignored.io", length=10),
        row(105, tcp=80, host="ping.example:80", method="POST", uri="/v1", length=32),
        row(106, "8.8.4.4", udp=123),
        row(107, tcp=443, sni="cdn.example.org", length=12),
        row(108, tcp=80, length=0),
        row(109, "1.1.1.1", tcp=53),
        row(110, query="gone.EXAMPLE."), row(111, query="gone.example"), row(112, query="1.in-addr.arpa"),
    ], 100)
    assert result["asked_only"] == {"gone.example": 2}
    sites = result["sites"]
    assert list(sites) == ["example.org", "ping.example", "8.8.4.4"]
    assert list(sites["example.org"]) == ["cdn.example.org", "stats.example.org"]
    assert sites["example.org"]["cdn.example.org"] == {
        "first_s": 3, "ports": ["tcp/443", "tcp/80"], "packets": 3, "named_by": ["dns", "tls"],
        "answered": True, "requests": [],
    }
    assert sites["ping.example"]["ping.example"]["requests"] == ["POST /v1"]
    assert sites["8.8.4.4"]["8.8.4.4"]["answered"] is None


def test_attempt_and_mixed_protocol():
    lines = [row(1, udp=123), row(2, tcp=443, length=0)]
    contact = summarise(lines, 0)["sites"]["5.5.5.5"]["5.5.5.5"]
    assert contact["answered"] is False
    assert contact["named_by"] == ["address"]


def test_hostile_packets():
    lines = ["", "nan\tbad", row("inf", tcp=80), row(1, "not.an.ip", tcp=443),
             row(1, tcp="1" * 5000), row(1, udp=99999), row(1, query="a\x1b[31m"),
             row(1, query="a" * 256), row(1, tcp=80, host="../bad", length=0)]
    lines += [row(2, tcp=80, method="GET", uri=f"/{i}\x1b" + "a" * 300) for i in range(22)]
    result = summarise(lines, 0)
    assert not result["asked_only"]
    contact = result["sites"]["5.5.5.5"]["5.5.5.5"]
    assert contact["packets"] == 23
    assert len(contact["requests"]) == 20
    assert all(len(r) <= 200 and "\x1b" not in r for r in contact["requests"])


def test_a_connection_has_one_name():
    """Two names, one address: only the one in the greeting was contacted."""
    result = summarise([
        row(1, response="True", query="a.example.com", answers="5.5.5.5"),
        row(1, response="True", query="telemetry.other.net", answers="5.5.5.5"),
        row(2, tcp=443, length=0, stream=0),
        row(3, tcp=443, sni="a.example.com", length=300, stream=0),
        row(4, tcp=443, length=80, stream=0),
        row(5, tcp=443, length=0, stream=1),
    ], 0)["sites"]
    assert result["example.com"]["a.example.com"] == {
        "first_s": 2, "ports": ["tcp/443"], "packets": 3, "named_by": ["tls"], "answered": True, "requests": []}
    assert result["other.net"]["telemetry.other.net"]["named_by"] == ["dns"]  # a connection without a greeting
    assert result["other.net"]["telemetry.other.net"]["packets"] == 1


def test_a_connection_without_a_dns_answer_is_one_contact():
    result = summarise([row(1, tcp=443, length=0, stream=0), row(2, tcp=443, sni="a.example.com", length=9, stream=0)], 0)
    assert result["sites"].keys() == {"example.com"}


def test_streams_of_tcp_and_udp_are_counted_apart():
    result = summarise([row(1, tcp=443, sni="a.example.com", stream=0), row(1, "6.6.6.6", udp=123, stream=0)], 0)
    assert result["sites"].keys() == {"example.com", "6.6.6.6"}


def test_a_greeting_that_was_never_looked_up_is_a_cover():
    """Tunnels and encrypted greetings show another name than the one the image asked for."""
    result = summarise([
        row(1, "1.1.1.1", udp=53, query="region1.tunnel.example"),
        row(1, response="True", query="region1.tunnel.example", answers="5.5.5.5"),
        row(2, tcp=443, sni="front.example.org", length=9, stream=0),
        row(3, "6.6.6.6", tcp=443, sni="unseen.example.net", length=9, stream=1),
    ], 0)
    assert [list(hosts) for hosts in result["sites"].values()] == [["region1.tunnel.example"], ["unseen.example.net"]]
    assert result["sites"]["tunnel.example"]["region1.tunnel.example"]["named_by"] == ["dns"]
    assert not result["asked_only"]


@pytest.mark.parametrize("query", ["4.3.2.1.in-addr.arpa", "<Root>"])
def test_a_question_without_a_host_still_contacts_the_server(query):
    result = summarise([row(1, "8.8.8.8", udp=53, query=query, stream=0), row(1, "1.1.1.1", udp=53, query=query)], 0)
    assert list(result["sites"]) == ["8.8.8.8"]
    assert not result["asked_only"]


def test_only_questions_to_our_own_dns_server_are_left_out():
    result = summarise([
        row(1, "1.1.1.1", udp=53, query="a.example.com"),
        row(2, "1.1.1.1", tcp=443, sni="cloudflare-dns.com", length=9, stream=0),
        row(3, "8.8.8.8", udp=53, query="b.example.com", stream=0),
    ], 0)
    assert list(result["sites"]) == ["cloudflare-dns.com", "8.8.8.8"]
    assert result["sites"]["8.8.8.8"]["8.8.8.8"]["ports"] == ["udp/53"]
    assert result["asked_only"] == {"a.example.com": 1, "b.example.com": 1}


def test_what_happened_before_the_image_started_is_not_its_contact():
    lines = [row(99.9, response="True", query="a.example.com", answers="5.5.5.5"), row(99.9, tcp=443, stream=0),
             row(100.0, "6.6.6.6", tcp=443, stream=1)]
    assert list(summarise(lines, 100)["sites"]) == ["6.6.6.6"]
