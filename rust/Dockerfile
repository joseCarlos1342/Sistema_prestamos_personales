# syntax=docker/dockerfile:1
# Contexto de build: raíz del repositorio.
# docker build -f rust/Dockerfile -t loan-system .

FROM rust:1.100-bookworm AS build
WORKDIR /src
COPY rust ./rust
WORKDIR /src/rust
RUN cargo build --release --locked -p loan-web -p loan-cli

FROM debian:bookworm-slim
RUN groupadd --system --gid 10001 loan \
    && useradd --system --uid 10001 --gid loan --home /var/lib/loan loan \
    && mkdir -p /var/lib/loan /var/backups/loan /opt/loan/static \
    && chown -R loan:loan /var/lib/loan /var/backups/loan
COPY --from=build /src/rust/target/release/loan-web /usr/local/bin/loan-web
COPY --from=build /src/rust/target/release/loan-cli /usr/local/bin/loan-cli
COPY --from=build /src/rust/crates/web/static /opt/loan/static
ENV DATABASE_PATH=/var/lib/loan/database.sqlite \
    STATIC_DIR=/opt/loan/static \
    BIND_ADDRESS=0.0.0.0:8080 \
    RUST_LOG=info,tower_http=warn
USER loan
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
    CMD ["/usr/local/bin/loan-cli", "--database", "/var/lib/loan/database.sqlite", "db", "check"]
CMD ["loan-web"]
