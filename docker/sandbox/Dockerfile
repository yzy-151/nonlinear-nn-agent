FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN groupadd --gid 65532 nnagent \
    && useradd --uid 65532 --gid 65532 --no-create-home --shell /usr/sbin/nologin nnagent

COPY requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

USER 65532:65532
WORKDIR /workspace

ENTRYPOINT []
