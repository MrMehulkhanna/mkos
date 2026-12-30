#!/usr/bin/env bash
# ============================================================================
#  test-upgrade.sh OLD.iso [--via latest|button|button-local] [--reuse] [--setup-first] [--age YYYY/MM/DD] — the update an installed PC
#  gets, rehearsed in QEMU before it ships.
#
#    sudo iso/test-upgrade.sh ~/.cache/mkos-iso/out/mkos-2026.11.18-x86_64.iso
#    sudo iso/test-upgrade.sh old.iso --via button
#    sudo iso/test-upgrade.sh old.iso --reuse --age 2026/11/18
#
#  --reuse  skip step 1 when an earlier run already installed the old release
#           (the VM writes to an overlay, so that disk stays as installed)
#  --setup-first  the user pressed "Set up the AI" before updating (12.30 left the
#           backend without its code then; the update has to repair that)
#  --age    first put every package back to that day (Arch Linux Archive), so
#           the update makes the jump of a PC that was not updated since. The
#           installer always fetches today's packages, which hides that jump.
#
#  1. installs the old release with its own installer (iso/test-live.sh)
#  2. boots it, points pacman at the real mirrors (not the host's cache, so
#     the jump is the one a real PC makes today)
#  3. updates it:
#       latest  this checkout's updater, fetched like the one-line bootstrap,
#               pulling this checkout's commit from a git daemon on the host
#       button  the old PC's own updater, as the Update button runs it; it
#               pulls github.com/MrMehulkhanna/mkos main (push first)
#       button-local  the same button, with GitHub's address answered by this
#               checkout's commit: what the button will do after a push
#  4. checks the result, reboots, and checks that the PC still comes up:
#     the desktop session, the shell staying up, no failed units, a clean
#     package database, the newest kernel running, the new defaults.
#  Needs what test-live.sh needs, plus git. The VM is always killed.
# ============================================================================
set -uo pipefail
ISO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "$ISO_DIR/.." && pwd)
# root reading the user's checkout: git allows it for the user behind sudo
export SUDO_UID=${SUDO_UID:-$(stat -c %u "$REPO")}
TESTED=$(git -C "$REPO" rev-parse HEAD)       # the commit under test: the files in the folder may change while this runs
[ -n "$TESTED" ] || { echo "cannot read the commit in $REPO" >&2; exit 2; }
W=${MKOS_TEST_DIR:-/var/tmp/mkos-upgrade-test}
OUT=$W/out
LOG=${W}.log
OVMF_CODE=/usr/share/edk2/x64/OVMF_CODE.4m.fd
OVMF_VARS=/usr/share/edk2/x64/OVMF_VARS.4m.fd
ISO="" VIA=latest REUSE=0 AGE="" SETUP=0
while [ $# -gt 0 ]; do
    case "$1" in
        --via) VIA=$2; shift 2 ;;
        --reuse) REUSE=1; shift ;;
        --setup-first) SETUP=1; shift ;;
        --age) AGE=$2; shift 2 ;;
        *) ISO=$1; shift ;;
    esac
done
[ "$(id -u)" -eq 0 ] || { echo "run with sudo" >&2; exit 2; }
[ -f "$ISO" ] || { echo "usage: test-upgrade.sh OLD.iso [--via latest|button]" >&2; exit 2; }

PASS=0 FAILS=0
ok()  { echo "  ✓ $*"; PASS=$((PASS + 1)); }
bad() { echo "  ✗ $*"; FAILS=$((FAILS + 1)); }
check() { local what=$1; shift; if "$@" >/dev/null 2>&1; then ok "$what"; else bad "$what"; fi; }
guest() { python3 "$ISO_DIR/test/qga.py" "$W/qga.sock" bash -c "$*"; }
if [ "${MKOS_TEST_2D:-0}" = 1 ]; then GPU=(-display none -vga virtio)
else GPU=(-display "egl-headless,rendernode=/dev/dri/renderD128" -device virtio-vga-gl); fi

QEMU_PID="" DAEMON_PID="" HTTP_PID="" CACHE_PID="" SRV=""
cleanup() {
    [ -n "$QEMU_PID" ] && { kill "$QEMU_PID" 2>/dev/null; sleep 1; kill -9 "$QEMU_PID" 2>/dev/null; }
    [ -n "$DAEMON_PID" ] && kill "$DAEMON_PID" 2>/dev/null
    [ -n "$HTTP_PID" ] && kill "$HTTP_PID" 2>/dev/null
    [ -n "$CACHE_PID" ] && kill "$CACHE_PID" 2>/dev/null
    [ -n "$SRV" ] && rm -rf "$SRV"
    QEMU_PID=""; DAEMON_PID=""; HTTP_PID=""
}
trap cleanup EXIT

DISK=$W/upgrade.qcow2
boot() {   # boot the installed disk and wait for its guest agent
    rm -f "$W/qga.sock"
    qemu-system-x86_64 -enable-kvm -machine q35 -cpu host -smp 4 -m 6144 \
        -drive if=pflash,format=raw,readonly=on,file="$OVMF_CODE" -drive if=pflash,format=raw,file="$W/vars-up.fd" \
        -drive file="$DISK",format=qcow2,if=virtio -nic user,model=virtio-net-pci \
        -chardev socket,path="$W/qga.sock",server=on,wait=off,id=qga0 \
        -device virtio-serial -device virtserialport,chardev=qga0,name=org.qemu.guest_agent.0 \
        "${GPU[@]}" -serial file:"$W/$1.serial" &
    QEMU_PID=$!
    python3 "$ISO_DIR/test/qga.py" "$W/qga.sock" --wait 300 >/dev/null
}
shot() {   # shot NAME — PNG of alex's screen, taken inside the VM. A minute after locking the screen is off: wake it first
    guest "uid=\$(id -u alex); sig=\$(ls /run/user/\$uid/hypr 2>/dev/null | head -n1); wl=\$(cd /run/user/\$uid && ls wayland-? 2>/dev/null | head -n1);
           runuser -u alex -- env XDG_RUNTIME_DIR=/run/user/\$uid WAYLAND_DISPLAY=\$wl HYPRLAND_INSTANCE_SIGNATURE=\$sig sh -c 'mkos-idle back; hyprctl dispatch \"hl.dsp.dpms({ action = \\\"on\\\" })\"; sleep 1; timeout 8 grim /tmp/shot.png' >/dev/null && base64 -w0 /tmp/shot.png" \
        | base64 -d >"$OUT/$1.png" 2>/dev/null
    [ -s "$OUT/$1.png" ]
}

echo "━━ 1. install the old release: $(basename "$ISO") ━━"
if [ "$REUSE" = 1 ] && [ -f "$W/target.img" ] && grep -q "installed from the live system" "$LOG" 2>/dev/null; then
    echo "    (using the disk installed by the last run)"
else MKOS_TEST_DIR=$W MKOS_TEST_OUT=$OUT bash "$ISO_DIR/test-live.sh" "$ISO" --install wipe-ext4 >"$LOG" 2>&1; fi
if grep -q "installed from the live system" "$LOG" && [ -f "$W/target.img" ]; then ok "the old release installed (log: $LOG)"
else bad "the old release did not install"; tail -n 20 "$LOG"; exit 1; fi
grep -E "✗" "$LOG" | sed 's/^/    (old release) /'

if [ "$VIA" != button ]; then
    # this checkout's commit, served the way GitHub serves main
    SRV=$(mktemp -d /var/tmp/mkos-upgrade-srv.XXXX)
    git clone -q --bare "$REPO" "$SRV/mkos.git"
    git -C "$SRV/mkos.git" symbolic-ref HEAD refs/heads/main 2>/dev/null
    git -C "$SRV/mkos.git" update-ref refs/heads/main "$TESTED"
    cp "$REPO/iso/airootfs/usr/local/bin/mkos-update" "$SRV/mkos-update"
    git daemon --reuseaddr --export-all --base-path="$SRV" --listen=127.0.0.1 --port=9418 "$SRV" >/dev/null 2>&1 &
    DAEMON_PID=$!
    python3 -m http.server 8091 --bind 127.0.0.1 --directory "$SRV" >/dev/null 2>&1 &
    HTTP_PID=$!
    git -C "$SRV/mkos.git" rev-parse -q --verify main >/dev/null || { echo "could not copy the checkout to $SRV" >&2; exit 1; }
    echo "    updating to $(git -C "$REPO" log -1 --format='%h %s')"
fi

echo "━━ 2. boot the old install ━━"
cp "$OVMF_VARS" "$W/vars-up.fd"
# Putting packages back downloads gigabytes from a slow archive, so with --reuse
# that disk is kept: finished it is the starting point of every later run, and an
# interrupted one carries on where it stopped.
aged=$W/aged-${AGE//\//-}.qcow2 aging=$W/aging-${AGE//\//-}.qcow2
[ "$REUSE" = 1 ] || rm -f "$aged" "$aging"
[ "$W/target.img" -nt "$aged" ] && rm -f "$aged"
[ "$W/target.img" -nt "$aging" ] && rm -f "$aging"
rm -f "$W/upgrade.qcow2"
base=$W/target.img fmt=raw
if [ -n "$AGE" ] && [ -f "$aged" ]; then base=$aged fmt=qcow2
elif [ -n "$AGE" ]; then
    DISK=$aging
    [ -f "$aging" ] || qemu-img create -q -f qcow2 -b "$W/target.img" -F raw "$aging" || exit 1
fi
[ "$DISK" = "$aging" ] || qemu-img create -q -f qcow2 -b "$base" -F "$fmt" "$W/upgrade.qcow2" || exit 1
if boot before; then ok "the old install boots"; else bad "the old install did not boot"; exit 1; fi
guest 'for i in $(seq 60); do s=$(systemctl is-system-running); case $s in running|degraded) exit 0;; esac; sleep 2; done' >/dev/null
guest "echo $(grep -E '^Server' /etc/pacman.d/mirrorlist | head -n 8 | base64 -w0) | base64 -d > /etc/pacman.d/mirrorlist"
if [ -n "$AGE" ] && [ "$DISK" != "$aging" ]; then
    ok "packages are as they were on $AGE (kept from an earlier run)"
elif [ -n "$AGE" ]; then
    # MKOS sleeps after 20 idle minutes, which froze this step. Until the next boot
    # only: the update itself must keep the PC awake on its own
    guest 'systemctl mask --runtime sleep.target suspend.target; rm -f /var/lib/pacman/db.lck /root/age.rc; mv -n /var/cache/pacman/pkg/download-*/*.pkg.tar.zst /var/cache/pacman/pkg/ 2>/dev/null; true' >/dev/null
    echo "    putting the packages back to $AGE"
    # this PC's own package cache often still has that day's versions; the archive is slow
    python3 -m http.server 8090 --bind 127.0.0.1 --directory /var/cache/pacman/pkg >/dev/null 2>&1 &
    CACHE_PID=$!
    guest "cp /etc/pacman.d/mirrorlist /root/mirrorlist.now; echo 'Server = https://archive.archlinux.org/repos/$AGE/\$repo/os/\$arch' > /etc/pacman.d/mirrorlist
           grep -q ^CacheServer /etc/pacman.conf || sed -i 's|^\[core\]|&\nCacheServer = http://10.0.2.2:8090|; s|^\[extra\]|&\nCacheServer = http://10.0.2.2:8090|' /etc/pacman.conf
           setsid -f bash -c 'for i in 1 2 3 4 5; do pacman -Syyuu --noconfirm --disable-download-timeout && break; sleep 5; done > /root/age.out 2>&1; pacman -Qu > /dev/null; pacman -Dk && ! grep -q \"^error: failed to commit\" <(tail -n 4 /root/age.out); echo \$? > /root/age.rc' </dev/null >/dev/null 2>&1" >/dev/null
    t0=$SECONDS
    while sleep 10; do
        [ -n "$(guest 'cat /root/age.rc 2>/dev/null')" ] && break
        [ $((SECONDS - t0)) -gt 2400 ] && break
    done
    if [ "$(guest 'cat /root/age.rc 2>/dev/null')" = 0 ]; then ok "packages are as they were on $AGE ($((SECONDS - t0)) s)"
    else bad "could not put the packages back"; guest 'tail -n 15 /root/age.out'; exit 1; fi
    guest 'mv /root/mirrorlist.now /etc/pacman.d/mirrorlist; rm -f /root/age.*; sync; systemctl poweroff' >/dev/null 2>&1
    for _ in $(seq 60); do kill -0 "$QEMU_PID" 2>/dev/null || break; sleep 1; done
    kill -0 "$QEMU_PID" 2>/dev/null && { bad "the aged install did not shut down"; exit 1; }
    mv "$aging" "$aged"
    DISK=$W/upgrade.qcow2
    qemu-img create -q -f qcow2 -b "$aged" -F qcow2 "$DISK" || exit 1
    if boot before; then ok "the aged install boots"; else bad "the aged install did not boot"; exit 1; fi
fi
# the installer pointed pacman at the host's cache; a real PC uses the mirrors
guest 'sed -i "/^CacheServer/d" /etc/pacman.conf'
pkgs_before=$(guest 'pacman -Q | sort' | base64 -w0)
kern_before=$(guest 'pacman -Q linux | cut -d" " -f2')
echo "    kernel before: $kern_before   wallpaper: $(guest 'sed -n "s/^still=//p" /home/alex/.config/mkos/wallpaper.state 2>/dev/null | xargs -r basename')"

if [ "$SETUP" = 1 ]; then
    # as the first-boot button runs it, after the desktop has been up for a while
    guest 'for i in $(seq 60); do pgrep -x quickshell >/dev/null && break; sleep 2; done; sleep 30' >/dev/null
    guest 'uid=$(id -u alex); cd /; export uid; setsid -f bash -c "runuser -u alex -- env HOME=/home/alex XDG_RUNTIME_DIR=/run/user/$uid DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$uid/bus AIOS_SETUP_UNATTENDED=1 aios-setup > /root/setup.out 2>&1; echo exit \$? >> /root/setup.out" </dev/null >/dev/null 2>&1' >/dev/null
    for _ in $(seq 90); do guest 'grep -q "^exit " /root/setup.out' >/dev/null 2>&1 && break; sleep 5; done
    guest 'cat /root/setup.out' >"$OUT/setup-before.out"
    echo "    AI setup before the update: $(tail -n1 "$OUT/setup-before.out"), code $(guest 'test -f /home/alex/aios/src/app.py' && echo there || echo missing), engine $(guest 'test -x /home/alex/aios/.venv/bin/python' && echo there || echo missing)"
fi

echo "━━ 3. update ($VIA) ━━"
t0=$SECONDS
if [ "$VIA" = latest ]; then
    guest 'curl -fsS http://10.0.2.2:8091/mkos-update -o /root/mkos-update && setsid -f bash -c "SUDO_USER=alex MKOS_UPDATE_REPO=git://10.0.2.2/mkos.git bash /root/mkos-update > /root/update.out 2>&1; echo \$? > /root/update.rc" </dev/null >/dev/null 2>&1' >/dev/null
else
    [ "$VIA" = button-local ] && guest 'git config --system url.git://10.0.2.2/mkos.git.insteadOf https://github.com/MrMehulkhanna/mkos.git'
    guest 'setsid -f bash -c "runuser -u alex -- sudo -n /usr/local/bin/mkos-update > /root/update.out 2>&1; echo \$? > /root/update.rc" </dev/null >/dev/null 2>&1' >/dev/null
fi
while sleep 20; do
    last=$(guest 'grep -v "^\s*$" /root/update.out | tail -n1' 2>/dev/null)
    printf '\r    %-74s' "${last:0:74}"
    [ -n "$(guest 'cat /root/update.rc 2>/dev/null')" ] && break
    [ $((SECONDS - t0)) -gt 5400 ] && break
done
echo
rc=$(guest 'cat /root/update.rc 2>/dev/null')
guest 'cat /root/update.out' >"$OUT/update.out" 2>/dev/null
if [ "$rc" = 0 ] && grep -q "UPDATE COMPLETED" "$OUT/update.out"; then ok "the update finished ($((SECONDS - t0)) s, log: $OUT/update.out)"
else bad "the update failed (exit ${rc:-none}, log: $OUT/update.out)"; tail -n 25 "$OUT/update.out"; fi
grep -q "Git fetch failed" "$OUT/update.out" && bad "the update fell back to the GitHub archive instead of the commit under test"
echo "    packages changed: $(comm -13 <(base64 -d <<<"$pkgs_before") <(guest 'pacman -Q | sort') | wc -l)"
check "the package database is consistent"     guest 'pacman -Dk'
check "every installed package's files are there" guest '! pacman -Qk 2>/dev/null | grep -v " 0 missing files"'
check "the new default wallpaper is set"        guest 'grep -q "^still=.*/mk-contour-ember.jpg" /home/alex/.config/mkos/wallpaper.state'
check "retired wallpapers are gone"             guest '! ls /home/alex/.local/share/wallpapers/deep-purple.png'
check "the new wallpapers arrived"              guest 'ls /home/alex/.local/share/wallpapers/live/live-mk-ripple.mp4'
check "the new AI and voice code arrived"       guest "echo '$(git -C "$REPO" show "$TESTED:src/app.py" | sha256sum | cut -d' ' -f1)  /home/alex/aios/src/app.py' | sha256sum -c"
check "the installed version is written down"  guest "grep -qx '$TESTED' /usr/local/share/aios/version"
check "a user's PC knows whether it is current" guest "su alex -c 'MKOS_UPDATE_REPO=git://10.0.2.2/mkos.git mkos-update --check-new' | grep -qx current"
check "the update window says the same"          guest "su alex -c 'MKOS_UPDATE_REPO=git://10.0.2.2/mkos.git mkos-update --check-json' | grep -q '\"state\": \"current\"'"
check "the desktop is back right after the update" guest 'for i in $(seq 15); do pgrep -x quickshell >/dev/null && exit 0; sleep 1; done; exit 1'
news=$(git -C "$REPO" show "$TESTED:desktop/quickshell/news/news.json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["releases"][0]["id"])')
check "the slides of this update are there"      guest "grep -q '\"to\": \"$news\"' /var/lib/mkos/news/updated.json && su alex -c 'test -r /var/lib/mkos/news/news.json && ls /var/lib/mkos/news/*.jpg'"
check "and the desktop shows them by itself"     guest "for i in \$(seq 20); do grep -q '\"newsSeen\": *\"$news\"' /home/alex/.config/quickshell/settings.json && exit 0; sleep 1; done; exit 1"
sleep 2; shot whats-new && ok "screenshot: $OUT/whats-new.png" || bad "no screenshot of the slides"
check "the engine for AI models is installed"   guest 'llama-server --version'
check "the new boot screen is in place"         guest "echo '$(git -C "$REPO" show "$TESTED:iso/airootfs/usr/share/mkos/boot-1080.png" | sha256sum | cut -d' ' -f1)  /boot/grub/mkos.png' | sha256sum -c"
check "the boot menu file is valid"             guest 'grub-script-check /boot/grub/grub.cfg'
check "the boot menu uses the MKOS theme"       guest 'grep -q "^set theme=.*/themes/mkos/theme.txt" /boot/grub/grub.cfg && test -s /boot/grub/themes/mkos/background.png && test -f /boot/grub/x86_64-efi/gfxmenu.mod'
check "nothing was skipped with a warning"      bash -c '! sed "s/\x1b\[[0-9;]*m//g" "$0" | grep -E "^ *! "' "$OUT/update.out"
check "a boot image exists for every kernel"    guest 'for k in /usr/lib/modules/*/pkgbase; do b=$(cat $k); test -s /boot/vmlinuz-$b && test -s /boot/initramfs-$b.img || exit 1; done'

echo "━━ 4. restart, the way the user would ━━"
guest 'systemctl reboot' >/dev/null 2>&1
for _ in $(seq 60); do kill -0 "$QEMU_PID" 2>/dev/null || break; python3 "$ISO_DIR/test/qga.py" "$W/qga.sock" --wait 1 >/dev/null 2>&1 || break; sleep 2; done
sleep 5
if python3 "$ISO_DIR/test/qga.py" "$W/qga.sock" --wait 300 >/dev/null; then ok "the updated PC boots"
else bad "the updated PC did not come back (see $W/before.serial)"; tail -n 30 "$W/before.serial"; exit 1; fi
failed=$(guest 'for i in $(seq 60); do s=$(systemctl is-system-running); case $s in running|degraded) break;; esac; sleep 2; done; systemctl --failed --no-legend --plain | cut -d" " -f1' | paste -sd' ')
[ -z "$failed" ] && ok "no failed units after the update" || bad "failed units: $failed"
check "it runs the newest installed kernel"     guest 'test "$(uname -r)" = "$(ls /usr/lib/modules | sort -V | tail -n1)"'
for _ in $(seq 60); do guest 'pgrep -x quickshell' >/dev/null 2>&1 && break; sleep 2; done
check "the AI backend answers"                  guest 'for i in $(seq 30); do curl -s -o /dev/null -m 2 http://127.0.0.1:8778/ && exit 0; sleep 2; done; exit 1'
check "the desktop session is up (Hyprland)"    guest 'pgrep -x Hyprland'
sleep 60
check "the shell is still up a minute later"    guest 'pgrep -x quickshell'
check "the shell did not crash since boot"      guest '! coredumpctl list --since "-10min" quickshell 2>/dev/null | grep -q quickshell'
shot after-update && ok "screenshot: $OUT/after-update.png" || bad "no screenshot after the update"
guest 'runuser -u alex -- mkos doctor 2>&1' >"$OUT/doctor.txt" 2>/dev/null
echo "    kernel: $kern_before -> $(guest 'pacman -Q linux | cut -d" " -f2')   doctor: $(tail -n1 "$OUT/doctor.txt" 2>/dev/null)"

echo
echo "passed: $PASS   failed: $FAILS   (logs and screenshots: $OUT)"
[ "$FAILS" -eq 0 ]
