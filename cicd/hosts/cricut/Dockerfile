# CutCraft (https://github.com/DnG-Crafts/CutCraft) pour Debian 13
# Usage : docker build --network host -o build - < Dockerfile    # depose build/cutcraft
# (--network host : le DNS ne repond pas depuis le reseau bridge de docker)
# Execution : necessite libwebkit2gtk-4.1-0 sur l'hote
FROM rust:1-slim-trixie AS build
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git pkg-config libwebkit2gtk-4.1-dev libgtk-3-dev libudev-dev \
    libdbus-1-dev libxkbcommon-dev libwayland-dev libssl-dev \
 && rm -rf /var/lib/apt/lists/*
ARG CUTCRAFT_REF=cec0fe07c33e02c6e06c303142c99e450ec7cff8
ARG JOBS=6
RUN git clone https://github.com/DnG-Crafts/CutCraft /src \
 && git -C /src checkout "$CUTCRAFT_REF"
WORKDIR /src
# target en tmpfs : economise le disque
RUN --mount=type=tmpfs,target=/src/target \
    cargo build --release --locked -j "$JOBS" -p cutcraft \
 && cp target/release/cutcraft /cutcraft

FROM scratch
COPY --from=build /cutcraft /
