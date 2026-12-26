#!/bin/sh
# Owns the network namespace of one measured image: closes the way to private networks, then records what leaves.
# The measured container joins this namespace without NET_ADMIN, so it cannot undo the rules.
set -eu

for tables in iptables ip6tables; do
    $tables -P INPUT DROP
    $tables -P FORWARD DROP
    $tables -A INPUT -i lo -j ACCEPT
    $tables -A OUTPUT -o lo -j ACCEPT
done
ip6tables -P OUTPUT DROP
iptables -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
for net in 0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 169.254.0.0/16 172.16.0.0/12 192.168.0.0/16 224.0.0.0/4 240.0.0.0/4; do
    iptables -A OUTPUT -d "$net" -j DROP
done
# Nothing measured here has a reason to send mail or to talk to a file share.
iptables -A OUTPUT -p tcp -m multiport --dports 25,139,445,465,587 -j DROP

me=$(ip -4 -o addr show dev eth0 | awk '{sub("/.*", "", $4); print $4; exit}')
payload='(ip[2:2] - ((ip[0] & 0xf) << 2) - ((tcp[12] & 0xf0) >> 2)) != 0'
exec tcpdump --immediate-mode -i eth0 -n -U -s 0 -w /tmp/recording.pcap \
    "ip and (src port 53 or (src host $me and (not tcp or tcp[tcpflags] & tcp-syn != 0 or $payload)))"
