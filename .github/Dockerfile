FROM ubuntu:26.04@sha256:d66b366dac61b575bee2aef07e9c26e8070096fbe84a3d4d3eb0da069b5d76db

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates dbus-x11 gjs gnome-shell libegl-mesa0 libgl1-mesa-dri \
    make python3-gi gir1.2-gstreamer-1.0 gstreamer1.0-pipewire \
    pipewire wireplumber curl jq xdg-desktop-portal \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1001 tester

# Do not advertise logind seats in a container without logind.
RUN if [ -d /run/systemd/seats ]; then rmdir /run/systemd/seats; fi

COPY --chown=tester:tester . /workspace
WORKDIR /workspace
ENV LIBGL_ALWAYS_SOFTWARE=1
CMD ["sh", "-c", "mkdir -p /run/dbus && dbus-daemon --system --fork --nopidfile && exec runuser -u tester -- make ci"]
