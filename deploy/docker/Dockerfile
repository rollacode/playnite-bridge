# syntax=docker/dockerfile:1
ARG RUST_IMAGE=rust:1.94.0-bookworm
ARG RUNTIME_IMAGE=debian:bookworm-slim
FROM ${RUST_IMAGE} AS build
WORKDIR /build/sync-backend
COPY sync-backend/ ./
ENV CARGO_BUILD_JOBS=2
RUN cargo test --locked --no-default-features \
    && cargo build --locked --release --no-default-features

FROM ${RUNTIME_IMAGE} AS runtime
ARG SOURCE_REVISION=uncommitted
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 bridge \
    && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /data bridge \
    && install -d -o 10001 -g 10001 -m 0700 /data
COPY --from=build /build/sync-backend/target/release/playnite-sync /opt/playnite-bridge/playnite-sync
COPY --from=build /build/sync-backend/static /opt/playnite-bridge/static
COPY deploy/docker/UPSTREAM_VERSION /opt/playnite-bridge/UPSTREAM_VERSION
COPY LICENSE /opt/playnite-bridge/LICENSE
RUN chmod -R a+rX /opt/playnite-bridge
LABEL org.opencontainers.image.source="https://github.com/rollacode/playnite-bridge" \
      org.opencontainers.image.revision="${SOURCE_REVISION}" \
      org.opencontainers.image.version="1.5.3-headless.5"
ENV HOME=/data
WORKDIR /data
USER 10001:10001
EXPOSE 19822
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl --fail --silent --max-time 4 http://127.0.0.1:19822/api/dashboard/overview > /dev/null || exit 1
ENTRYPOINT ["/opt/playnite-bridge/playnite-sync", "--headless", "--config", "/etc/playnite-bridge/config.toml"]
