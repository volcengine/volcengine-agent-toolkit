FROM node:22-bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 ca-certificates curl git ripgrep unzip && rm -rf /var/lib/apt/lists/*
RUN npm install --global @volcengine/cli@2.0.1 \
    && mv /usr/local/bin/ve /usr/local/bin/ve-real

# Only client code enters this image; scenario data and server traces stay outside it.
COPY ve_client.py /usr/local/bin/ve
COPY curl_client.py /usr/local/bin/curl
COPY client.py sitecustomize.py http_routes.py /opt/mock-client/
ENV PYTHONPATH=/opt/mock-client
RUN chmod +x /usr/local/bin/ve /usr/local/bin/curl

ARG WITH_AGENT=0
RUN if [ "$WITH_AGENT" = "1" ]; then \
    curl -fsSL https://code.byted.org/api/tos-proxy/download/traex_install.sh \
      | TRAEX_INSTALL_ASSUME_YES=1 sh; fi

ENV PATH=/root/.local/bin:$PATH \
    MOCK_API_ENDPOINT=https://mock-api:8443 \
    VOLCENGINE_CLI_DISABLE_UPDATE_CHECK=1 \
    VE_CALLER_TYPE=ai_agent \
    VE_CALLER_NAME=trae \
    VE_SKILL_NAME=volcengine-incident-investigation

ENTRYPOINT ["python3", "/opt/mock-client/client.py"]
