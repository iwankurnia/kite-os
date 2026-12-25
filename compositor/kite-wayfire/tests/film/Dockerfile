# What the films of KiteOS's plug-ins need: Debian 13's Wayfire and wlroots with
# their headers and a compiler, a Wayland client in Python, and an X11 one.
FROM debian:trixie
RUN sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/debian.sources && apt-get update -q \
 && apt-get install -y -q --no-install-recommends dpkg-dev build-essential ccache gdb wayfire wayfire-dev g++ meson ninja-build pkg-config \
    nlohmann-json3-dev libgdk-pixbuf-2.0-dev wayland-protocols libwayland-bin libinput-dev xwayland \
    python3-gi gir1.2-gtk-3.0 gir1.2-gtk-4.0 python3-gi-cairo python3-pywayland python3-cffi-backend python3-numpy python3-pil fonts-dejavu-core shared-mime-info adwaita-icon-theme x11-utils bubblewrap \
 && apt-get build-dep -y -q --only-source wayfire=0.9.0-5 && rm -rf /var/lib/apt/lists/*
