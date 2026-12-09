ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base:3.21
FROM ${BUILD_FROM}

# python3 + paho-mqtt; everything else is the standard library (urllib).
RUN apk add --no-cache python3 py3-pip tzdata ca-certificates \
    && pip3 install --no-cache-dir --break-system-packages "paho-mqtt>=1.6"

WORKDIR /app
COPY app.py zte.py orange.py /app/
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD ["/run.sh"]
