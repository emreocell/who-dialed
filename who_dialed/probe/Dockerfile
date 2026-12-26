FROM alpine:3
RUN apk add --no-cache iproute2 iptables tcpdump tshark
COPY probe.sh /probe.sh
RUN sed -i 's/\r$//' /probe.sh
ENTRYPOINT ["sh", "/probe.sh"]
