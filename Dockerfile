# syntax=docker/dockerfile:1
# Pipeline CLI image for `rzms` on AlmaLinux 10 Micro.
# Python 3.15 comes from uv's managed standalone CPython (EL10 packages only ship 3.12).
# Credentials via env at runtime; no secrets baked in.

FROM ghcr.io/astral-sh/uv:0.13.15 AS uv

FROM almalinux/10-base:latest AS builder

COPY --from=uv /uv /usr/local/bin/uv

WORKDIR /src

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_INSTALL_DIR=/python \
    UV_PYTHON_PREFERENCE=only-managed

ARG VERSION=0.0.0
ENV UV_DYNAMIC_VERSIONING_BYPASS=${VERSION}

COPY pyproject.toml README.md LICENSE ./
COPY src ./src

# Pin 3.15.3 (matches .python-version / packaging); bare "3.15" may resolve to an alpha.
RUN uv python install 3.15.3 \
 && uv venv --python 3.15.3 /opt/venv \
 && . /opt/venv/bin/activate \
 && uv build \
 && uv pip install --no-cache dist/*.whl \
 && groupadd --gid 65532 rzms \
 && useradd --uid 65532 --gid 65532 --home-dir /work --shell /sbin/nologin rzms \
 && mkdir -p /work \
 && chown rzms:rzms /work

FROM almalinux/10-micro:10 AS runtime

COPY --from=builder /etc/passwd /etc/passwd
COPY --from=builder /etc/group /etc/group
COPY --from=builder /python /python
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder --chown=rzms:rzms /work /work

ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

ARG VERSION=0.0.0
ARG REVISION=unknown

LABEL org.opencontainers.image.title="iana-rzms-sdk" \
      org.opencontainers.image.description="Pipeline CLI for the IANA RZMS API" \
      org.opencontainers.image.source="https://github.com/davidgroves/iana-rzms-sdk" \
      org.opencontainers.image.url="https://github.com/davidgroves/iana-rzms-sdk" \
      org.opencontainers.image.documentation="https://github.com/davidgroves/iana-rzms-sdk#readme" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"

WORKDIR /work
USER rzms:rzms

ENTRYPOINT ["rzms"]
CMD ["--help"]
