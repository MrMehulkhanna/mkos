#!/usr/bin/env bash
# An invisible desktop for tests: its own compositor (labwc), session bus and
# accessibility bus. Nothing it runs can touch the windows, keyboard or files
# of the person using this PC.
#
#   tools/test-desktop.sh start            start it (needs: labwc)
#   tools/test-desktop.sh run CMD…         run a program in it
#   tools/test-desktop.sh stop
#   MKOS_TEST_NAME=second tools/test-desktop.sh start    another one beside it
set -uo pipefail
N=mkos-test${MKOS_TEST_NAME:+-$MKOS_TEST_NAME}
RUN=/run/user/$(id -u)/$N; D=${MKOS_TEST_HOME:-${XDG_CACHE_HOME:-$HOME/.cache}/$N-desktop}
inside() {
    env -u DISPLAY -u HYPRLAND_INSTANCE_SIGNATURE -u NO_AT_BRIDGE XDG_RUNTIME_DIR="$RUN" HOME="$D/home" XDG_CONFIG_HOME="$D/home/.config" \
        XDG_CACHE_HOME="$D/home/.cache" XDG_DATA_HOME="$D/home/.local/share" XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=test \
        QT_QPA_PLATFORM=wayland GDK_BACKEND=wayland QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 MKOS_TEST_DESKTOP=1 "$@"
}
case "${1:-}" in
    start)
        command -v labwc >/dev/null || { echo "needs labwc (sudo pacman -S labwc)" >&2; exit 2; }
        "$0" stop; rm -rf "$RUN"; mkdir -p "$RUN" "$D/home/Documents" "$D/home/Downloads"; chmod 700 "$RUN"
        systemd-run --user --quiet --collect --unit="$N-desktop" --setenv=MKOS_TEST_NAME="${MKOS_TEST_NAME:-}" --setenv=MKOS_TEST_HOME="${MKOS_TEST_HOME:-}" "$(readlink -f "$0")" _serve
        for _ in $(seq 40); do [ -e "$RUN/ready" ] && break; sleep 0.25; done
        [ -e "$RUN/ready" ] || { echo "the test desktop did not start" >&2; exit 1; } ;;
    _serve)
        inside env -u WAYLAND_DISPLAY -u DBUS_SESSION_BUS_ADDRESS WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman \
            dbus-run-session -- bash -c 'echo "$DBUS_SESSION_BUS_ADDRESS" > $XDG_RUNTIME_DIR/bus-address
                /usr/lib/at-spi-bus-launcher --launch-immediately & sleep 0.5; /usr/lib/at-spi2-registryd &
                exec labwc -s "touch $XDG_RUNTIME_DIR/ready"' ;;
    run) shift
        inside DBUS_SESSION_BUS_ADDRESS="$(cat "$RUN/bus-address")" WAYLAND_DISPLAY="$(cd "$RUN" && ls | grep -m1 -E '^wayland-[0-9]+$')" "$@" ;;
    stop) systemctl --user stop "$N-desktop" 2>/dev/null; true ;;
    *) sed -n '2,10p' "$0"; exit 2 ;;
esac
