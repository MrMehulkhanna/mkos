#!/usr/bin/env bash
# Static + unit checks for the ISO tree. No root, no disks, no network.
#   tests/iso_checks.sh
set -uo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
AIRO=$REPO/iso/airootfs
pass=0; fail=0
ok()  { pass=$((pass + 1)); printf '  \033[32m✓\033[0m %s\n' "$*"; }
bad() { fail=$((fail + 1)); printf '  \033[31m✗\033[0m %s\n' "$*"; }
check() { local name=$1; shift; if "$@" >/dev/null 2>&1; then ok "$name"; else bad "$name"; fi; }
eq() { [ "$2" = "$3" ] && ok "$1" || bad "$1  (want '$3', got '$2')"; }
section() { printf '\n\033[1m%s\033[0m\n' "$*"; }

section "shell syntax"
while IFS= read -r f; do
    check "bash -n ${f#"$REPO"/}" bash -n "$f"
done < <(find "$REPO/iso" -type f \( -name '*.sh' -o -perm -u+x \) -exec grep -lE '^#!.*(ba)?sh' {} + ; find "$AIRO/usr/local/lib" -name '*.sh')
while IFS= read -r f; do
    check "python syntax ${f#"$REPO"/}" python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$f"
done < <(grep -lE '^#!.*python' "$AIRO"/usr/local/bin/* 2>/dev/null)

# shellcheck source=../iso/airootfs/usr/local/lib/mkos/hwdetect.sh
. "$AIRO/usr/local/lib/mkos/hwdetect.sh"

section "CPU microcode"
eq "Intel → intel-ucode"   "$(mkos_ucode GenuineIntel)" "intel-ucode"
eq "AMD → amd-ucode"       "$(mkos_ucode AuthenticAMD)" "amd-ucode"
eq "unknown → nothing"     "$(mkos_ucode SomethingElse)" ""

section "GPU drivers (real lspci -nn lines)"
INTEL='00:02.0 VGA compatible controller [0300]: Intel Corporation Alder Lake-P GT2 [Iris Xe Graphics] [8086:46a6] (rev 0c)'
RTX4050='01:00.0 3D controller [0302]: NVIDIA Corporation AD107M [GeForce RTX 4050 Max-Q / Mobile] [10de:28a1] (rev a1)'
GTX1060='01:00.0 VGA compatible controller [0300]: NVIDIA Corporation GP106 [GeForce GTX 1060 6GB] [10de:1c03] (rev a1)'
RADEON='03:00.0 VGA compatible controller [0300]: Advanced Micro Devices, Inc. [AMD/ATI] Navi 23 [Radeon RX 6600] [1002:73ff] (rev c7)'
ETH='02:00.0 Ethernet controller [0200]: Intel Corporation Ethernet Controller I225-V [8086:15f3] (rev 03)'
eq "Intel iGPU"                       "$(mkos_gpu_pkgs "$INTEL")"            "mesa vulkan-intel intel-media-driver"
eq "Intel + RTX 4050 (hybrid laptop)" "$(mkos_gpu_pkgs "$INTEL"$'\n'"$RTX4050")" "mesa vulkan-intel intel-media-driver nvidia-open nvidia-utils"
# on many hybrid laptops the iGPU is a "Display controller" (class 0380), not VGA
IGPU_0380='00:02.0 Display controller [0380]: Intel Corporation Raptor Lake-P [Iris Xe Graphics] [8086:a7a0] (rev 04)'
RTX4050_VGA='01:00.0 VGA compatible controller [0300]: NVIDIA Corporation AD107M [GeForce RTX 4050 Max-Q / Mobile] [10de:28a1] (rev a1)'
eq "iGPU listed as Display controller" "$(mkos_gpu_pkgs "$IGPU_0380"$'\n'"$RTX4050_VGA")" "mesa vulkan-intel intel-media-driver nvidia-open nvidia-utils"
eq "'Corporation' is not AMD"         "$(mkos_gpu_pkgs "$RTX4050")"          "nvidia-open nvidia-utils"
eq "pre-Turing NVIDIA → nouveau"      "$(mkos_gpu_pkgs "$GTX1060")"          "mesa vulkan-nouveau"
eq "AMD Radeon"                       "$(mkos_gpu_pkgs "$RADEON")"           "mesa vulkan-radeon xf86-video-amdgpu"
eq "non-GPU Intel device ignored"     "$(mkos_gpu_pkgs "$ETH")"              "mesa"
eq "nothing detected → mesa"          "$(mkos_gpu_pkgs "")"                  "mesa"

section "GPU detection under the installer's strict mode"
# the engine runs with set -Eeuo pipefail and an ERR trap; detection must never
# trip it (no NVIDIA GPU used to fire the trap inside $(…) and unmount the target)
VIRTIO='00:03.0 VGA compatible controller [0300]: Red Hat, Inc. Virtio 1.0 GPU [1af4:1050] (rev 01)'
for g in "$VIRTIO" "$INTEL" "$RADEON"; do
    out=$(bash -c 'set -Eeuo pipefail; shopt -s inherit_errexit; . "$1"; trap "echo TRAPPED" ERR; mkos_gpu_pkgs "$2"' _ "$AIRO/usr/local/lib/mkos/hwdetect.sh" "$g" 2>&1)
    [[ "$out" != *TRAPPED* ]] && ok "no error trap for: ${g:46:40}" || bad "error trap fired for: ${g:46:40}"
done
check "the engine's error trap ignores subshells" grep -q '\[ "\$BASHPID" = "\$\$" \] || return "\$rc"' "$AIRO/usr/local/bin/mkos-install-engine"

section "free-space detection (parted -sm output)"
WIN='BYT;
/dev/nvme0n1:488386MiB:nvme:512:512:gpt:disk;
1:1.00MiB:100MiB:99MiB:fat32:EFI:esp;
2:100MiB:116MiB:16MiB::MSR:msftres;
3:116MiB:336000MiB:335884MiB:ntfs:Windows:msftdata;
1:336000MiB:488386MiB:152386MiB:free;'
FULL='BYT;
/dev/sda:476940MiB:scsi:512:512:gpt:disk;
1:1.00MiB:476940MiB:476939MiB:ntfs:Data:msftdata;'
SMALL='BYT;
1:476000MiB:486000MiB:10000MiB:free;'
eq "finds 148 GiB after Windows" "$(mkos_largest_free "$WIN")"   "336000MiB 488386MiB 152386"
eq "no free space → empty"       "$(mkos_largest_free "$FULL")"  ""
eq "< 30 GiB free is ignored"    "$(mkos_largest_free "$SMALL")" ""
eq "custom minimum honoured"     "$(mkos_largest_free "$SMALL" 8000)" "476000MiB 486000MiB 10000"

section "installer safety guards"
ENG=$AIRO/usr/local/bin/mkos-install-engine
INST=$AIRO/usr/local/bin/mkos-install
GUI=$AIRO/usr/local/share/mkos/installer
check "refuses the USB drive it runs from"      grep -q "is the USB drive MKOS is running from" "$ENG"
check "requires UEFI"                           grep -q "MKOS needs UEFI" "$ENG"
check "plan values are parsed, never executed"  grep -q "only known keys, never executed" "$ENG"
check "saves the partition table first"         grep -q 'sfdisk --dump "$DISK"' "$ENG"
check "Windows shrink: test run before the real one" grep -q -- '--no-action --size "$FS_BYTES"' "$ENG"
check "Windows shrink: NTFS sized to its partition"  grep -q 'FS_BYTES=$((NEW_MIB \* 1048576))' "$ENG"
check "Windows shrink: verified before going on" grep -q "does not look healthy after shrinking" "$ENG"
check "never formats a foreign EFI partition"   grep -q "MKOS won't change it" "$ENG"
check "test runs never touch the host firmware" grep -q -- '--no-nvram' "$ENG"
check "text installer: erase needs ERASE"       grep -q 'WORD=ERASE' "$INST"
check "text installer: connects Wi-Fi first"    grep -q 'online()' "$INST"
check "text installer hands off to the engine"  grep -q 'mkos-install-engine "$PLAN"' "$INST"
check "graphical installer: erase needs a tick" grep -q 'wipeConfirmed' "$GUI/State/Inst.qml"
check "graphical installer hands off to the engine" grep -q 'mkos-install-engine' "$GUI/State/Inst.qml"
check "partition installer folded into the main one" grep -q 'exec /usr/local/bin/mkos-install' "$AIRO/usr/local/bin/mkos-install-partition"
check "disk probe is valid python"              python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$AIRO/usr/local/lib/mkos/install_probe.py"
check "dock entry opens the graphical installer" grep -q '^Exec=/usr/local/bin/mkos-installer$' "$AIRO/usr/share/applications/mkos-install.desktop"
check "graphical installer launcher is executable" test -x "$AIRO/usr/local/bin/mkos-installer"

section "The assistant's off switch"
t=$(mktemp -d); mkdir -p "$t/usr/lib/systemd/user/aios.service.d"; echo old > "$t/usr/lib/systemd/user/aios.service.d/10-praxis.conf"
# shellcheck disable=SC2034  # the updater's own lines read it
( SRC_REPO="$AIRO/../.."; systemctl() { :; }
  copy_tree_sudo() { mkdir -p "$t$2"; cp -a "$1/." "$t$2/"; }
  as_root() { local a=() x; for x in "$@"; do case $x in /*) a+=("$t$x") ;; *) a+=("$x") ;; esac; done; "${a[@]}"; }
  eval "$(sed -n '/^    if \[ -d "$SRC_REPO\/iso\/airootfs\/usr\/lib\/systemd\/user" \]/,/^    fi/p' "$AIRO/usr/local/bin/mkos-update")" ) >/dev/null 2>&1
check "an update makes it hold after the next login" grep -q '^ConditionPathExists=!%h/.config/mkos/ai-off$' "$t/usr/lib/systemd/user/aios.service.d/10-mkos.conf"
check "the rule under the old name goes away" test ! -e "$t/usr/lib/systemd/user/aios.service.d/10-praxis.conf"
check "the switch writes the file that rule looks at" grep -q 'CFG/ai-off"' "$AIRO/usr/local/bin/mkos-mode"
rm -rf "$t"

section "MKOS apps"
for how in installer updater; do
    t=$(mktemp -d)
    if [ $how = installer ]; then
        # shellcheck disable=SC2034  # the sourced file reads it
        ( MKOS_SRC="$AIRO"; set +eu; . "$AIRO/usr/local/lib/mkos/install-common.sh"; mkos_copy_assets "$t" ) >/dev/null 2>&1
    else
        # shellcheck disable=SC2034  # the sourced file reads it
        ( SRC_REPO="$AIRO/../.."; as_root() { local a=("$@"); a[-1]="$t${a[-1]}"; "${a[@]}"; }
          eval "$(sed -n '/^    for f in "$SRC_REPO".*mimeapps.list/,/^    done/p' "$AIRO/usr/local/bin/mkos-update")" ) >/dev/null 2>&1
    fi
    check "$how delivers every app and the defaults" bash -c "test -f '$t/usr/share/applications/mimeapps.list' && for f in '$AIRO'/usr/share/applications/mkos-*.desktop; do case \$f in */mkos-install.desktop) ;; *) test -f '$t/usr/share/applications/'\${f##*/} || exit 1 ;; esac; done"
    check "$how leaves the live-only entry out" test ! -e "$t/usr/share/applications/mkos-install.desktop"
    rm -rf "$t"
done
t=$(mktemp -d)
# shellcheck disable=SC2034  # the sourced file reads it
( MKOS_SRC="$AIRO"; set +eu; . "$AIRO/usr/local/lib/mkos/install-common.sh"; mkos_copy_assets "$t" ) >/dev/null 2>&1
check "the App Store knows its source on a fresh install" cmp -s "$AIRO/usr/share/mkos/flathub.flatpakrepo" "$t/usr/share/mkos/flathub.flatpakrepo"
check "app pictures are looked up in one place" bash -c "! grep -rnE 'iconPath\\((slot\.|root\.|entry\.|e\b)' '$REPO/desktop/quickshell' --include=*.qml"
rm -rf "$t"
check "every MKOS app has its own icon" bash -c "for f in '$AIRO'/usr/share/applications/mkos-*.desktop; do i=\$(sed -n 's/^Icon=//p' \$f); case \$i in mkos-*) ;; *) exit 1 ;; esac; test -f '$AIRO/usr/share/icons/hicolor/scalable/apps/'\$i.svg || exit 1; done"
check "its window toolkit is in the package list" bash -c "grep -qx gtk4 '$AIRO/../packages.x86_64' && grep -qx libadwaita '$AIRO/../packages.x86_64'"

section "live session"
check "installer app entry is valid"      bash -c "if command -v desktop-file-validate >/dev/null 2>&1; then desktop-file-validate '$AIRO/usr/share/applications/mkos-install.desktop'; else grep -q '^\[Desktop Entry\]' '$AIRO/usr/share/applications/mkos-install.desktop' && grep -q '^Exec=/usr/local/bin/mkos-installer' '$AIRO/usr/share/applications/mkos-install.desktop' && grep -q '^Type=Application' '$AIRO/usr/share/applications/mkos-install.desktop'; fi"
check "live user setup only on live media" grep -q "ConditionPathExists=/run/archiso" "$AIRO/etc/systemd/system/mkos-live-setup.service"
check "live setup service is enabled"      test -L "$AIRO/etc/systemd/system/multi-user.target.wants/mkos-live-setup.service"
check "autologin targets 'mkos'"         grep -q -- "--autologin mkos" "$AIRO/etc/systemd/system/getty@tty1.service.d/autologin.conf"
check "login goes straight to the desktop"  bash -c "! grep -q mkos-welcome '$AIRO/etc/skel/.bash_profile'"
check "welcome offers the installer"       grep -q 'action=install' "$AIRO/usr/local/bin/mkos-first-boot"

section "installed system = live desktop"
. "$AIRO/usr/local/lib/mkos/install-common.sh"
DESK=$(mktemp); trap 'rm -f "$DESK"' EXIT
sed '/^# @live-only/,$d' "$REPO/iso/packages.x86_64" | grep -vE '^\s*(#|$)' > "$DESK"   # as build.sh does
PKGS=$(MKOS_DESKTOP_LIST=$DESK MKOS_REPO_DIR=/nonexistent mkos_packages)
has() { grep -qx "$1" <<<"$PKGS"; }
check "@live-only marker splits the list"      grep -q '^# @live-only' "$REPO/iso/packages.x86_64"
for p in base linux grub polkit-kde-agent adwaita-fonts pavucontrol jq python networkmanager bluez; do
    check "installs $p" has "$p"
done
for p in vulkan-nouveau libva-intel-driver waybar polkit-gnome ttf-jetbrains-mono-nerd; do
    check "does not install $p" bash -c "! grep -qx '$p' <<<\"\$1\"" _ "$PKGS"
done
check "the engine installs the shared list"     grep -q 'mkos_packages' "$AIRO/usr/local/bin/mkos-install-engine"
svc_has() { mkos_target_services | grep -qx "$1"; }
for u in NetworkManager bluetooth power-profiles-daemon earlyoom fstrim.timer; do
    check "targets enable $u" svc_has "$u"
done
for p in wtype earlyoom ntfsprogs; do check "installs $p" has "$p"; done
check "memory tuning ships to targets"         bash -c "grep -q '80-mkos-memory.conf' '$AIRO/usr/local/lib/mkos/install-common.sh' && test -f '$AIRO/etc/sysctl.d/80-mkos-memory.conf'"
check "AI service limits ship to targets"      bash -c "grep -q 'aios.service.d' '$AIRO/usr/local/lib/mkos/install-common.sh' && grep -q OOMScoreAdjust '$AIRO/usr/lib/systemd/user/aios.service.d/10-mkos.conf'"
check "zram swap is configured"                grep -q '^\[zram0\]' "$AIRO/etc/systemd/zram-generator.conf"

section "live network & remote access"
check "NetworkManager runs the live network"   grep -q 'NetworkManager.service "$UNITS/multi-user.target.wants' "$REPO/iso/build.sh"
check "releng's iwd/networkd are switched off" bash -c "grep -q 'iwd.service' '$REPO/iso/build.sh' && grep -q 'systemd-networkd.service' '$REPO/iso/build.sh'"
check "Bluetooth runs in the live session"     grep -q 'bluetooth.target.wants/bluetooth.service' "$REPO/iso/build.sh"
check "sshd is off on live media"              grep -q 'rm -f "$UNITS/multi-user.target.wants/sshd.service"' "$REPO/iso/build.sh"
check "live account never logs in over SSH"    grep -qE '^\s*PasswordAuthentication no' "$AIRO/etc/ssh/sshd_config.d/10-mkos-live.conf"

section "keybinds only call what MKOS ships"
LUA=$REPO/desktop/hypr/hyprland.lua
while IFS= read -r c; do
    # shellcheck disable=SC2088  # the bind text itself holds a literal ~
    case "$c" in
        "~/.config/hypr/scripts/"*) check "script $c" test -x "$REPO/desktop/hypr/scripts/${c##*/}" ;;
        mkos-*)                    check "tool $c"   test -x "$AIRO/usr/local/bin/$c" ;;
    esac
done < <(grep -o 'exec_cmd("[^" ]*' "$LUA" | sed 's/exec_cmd("//' | sort -u)
check "no exec starts with '[' (Hyprland reads it as rules)" bash -c "! grep -qE 'exec_cmd\\(\"\\[' '$LUA'"
check "no binds into ~/aios (absent until AI setup)" bash -c "! grep -q 'exec_cmd(\"~/aios' '$LUA'"
check "no binds through /tmp pipes"            bash -c "! grep -q '/tmp/qs-ipc-pipe' '$LUA'"
check "autostarted polkit agent is installed"  bash -c "! grep -q polkit-kde-authentication-agent '$LUA' || grep -qx polkit-kde-agent '$DESK'"

section "branding"
check "installer icon is shipped"   bash -c "grep -q '^Icon=mkos-install$' '$AIRO/usr/share/applications/mkos-install.desktop' && test -s '$AIRO/usr/share/icons/hicolor/scalable/apps/mkos-install.svg'"
check "os-release logo is shipped"  test -s "$AIRO/usr/share/icons/hicolor/scalable/apps/$(sed -n 's/^LOGO=//p' "$AIRO/usr/lib/mkos/os-release").svg"
check "os-release says MKOS"   grep -q '^ID=mkos' "$AIRO/usr/lib/mkos/os-release"
check "tmpfiles keeps branding"  grep -q '/usr/lib/mkos/os-release' "$AIRO/usr/lib/tmpfiles.d/mkos.conf"
check "the installer gives the system its own identity" bash -c "grep -q 'usr/lib/mkos/os-release' '$AIRO/usr/local/bin/mkos-install-engine'"
check "the installer renames the boot menu entry" bash -c "grep -q 'interface_branding: MKOS' '$AIRO/usr/local/bin/mkos-install-engine'"
for _p in gst-plugins-good gst-libav gst-plugins-bad wf-recorder deskflow papirus-icon-theme; do
    check "$_p is installed on disk, not just in the live session" \
        bash -c "sed '/^# @live-only/,\$d' '$REPO/iso/packages.x86_64' | grep -qx '$_p'"
done
check "an icon theme ships for GTK apps" bash -c "grep -qx papirus-icon-theme '$REPO/iso/packages.x86_64' && grep -qx adwaita-icon-theme '$REPO/iso/packages.x86_64'"
check "GTK is pointed at that icon theme" bash -c "grep -q gtk-icon-theme-name '$AIRO/etc/skel/.config/gtk-3.0/settings.ini'"
check "no /home/mk in the image" bash -c "! grep -rIl '/home/mk' '$AIRO' '$REPO/desktop'"

section "packages"
# The names no repository knows. One call for all of them: one per name took minutes on a busy PC.
unknown() {
    local out
    out=$(LC_ALL=C pacman -Si "$@" 2>&1 >/dev/null) && return
    sed -n "s/^error: package '\(.*\)' was not found$/\1/p" <<<"$out" | grep . || echo "(pacman: ${out%%$'\n'*})"
}
if command -v pacman >/dev/null; then
    check "a package that does not exist is noticed" test "$(unknown bash mkos-no-such-package jq)" = mkos-no-such-package
    mapfile -t names < <(grep -vE '^\s*(#|$)' "$REPO/iso/packages.x86_64")
    missing=$(unknown "${names[@]}")
    [ -z "$missing" ] && ok "every live package exists in the repos" || bad "unknown packages: $missing"
    # what the installers pacstrap (the bundled AUR packages come from the ISO's [mkos] repo)
    mapfile -t names <<<"$PKGS"
    missing=$(unknown "${names[@]}")
    [ -z "$missing" ] && ok "every package the installers request exists" || bad "installers would fail on: $missing"
    # optional app bundles ([multilib] packages are only checked when this host has that repository)
    mapfile -t names < <(mkos_app_bundles | cut -d'|' -f4 | tr ' ' '\n' | grep . | { if pacman -Sl multilib >/dev/null 2>&1; then cat; else grep -vE '^(lib32-|steam$)'; fi; })
    missing=$(unknown "${names[@]}")
    [ -z "$missing" ] && ok "every app-bundle package exists" || bad "app bundles would fail on: $missing"
fi

# ── build safety: only one ISO build at a time ──────────────────────────────
check "the ISO builder refuses to run twice at once (flock)" \
    grep -q 'flock -n 9' "$REPO/iso/build.sh"

# ── boot safety: nothing may rewrite boot config silently ──────────────────
# An update once left a PC in emergency mode: boot config rewritten in place
# and rebuilt with every error hidden. These patterns must never come back.
B="$REPO/iso/airootfs/usr/local/bin"
check "updater never rebuilds the GRUB menu with errors hidden" \
    bash -c "! grep -E 'grub-mkconfig[^|]*>/dev/null 2>&1 \|\| true' '$B/mkos-update'"
check "updater never rewrites the mkinitcpio MODULES line in place" \
    bash -c "! grep -E \"sed -i 's/\\^MODULES=\" '$B/mkos-update' '$B/mkos-install-engine'"
check "updater verifies boot images after rebuilding" grep -q 'initramfs_ok' "$B/mkos-update"
check "installer refuses a boot menu without root=" grep -q "refusing to finish" "$B/mkos-install-engine"
check "installer applies network hardening" grep -q '/usr/local/bin/mkos-harden' "$B/mkos-install-engine"
check "updater applies network hardening" grep -q 'mkos-harden' "$B/mkos-update"
check "ssh hardening turns password login off" grep -q '^PasswordAuthentication no' "$B/mkos-harden"
check "firewall never trusts link-local from Wi-Fi" grep -q 'ip saddr 169.254.0.0/16 iifname != "wl\*" accept' "$B/mkos-harden"
check "updater keeps the sshd-enable sudo rule" grep -q 'restart-shell, /usr/bin/systemctl enable --now sshd' "$B/mkos-update"
check "hotspot packages are in the ISO" bash -c "grep -qx hostapd '$REPO/iso/packages.x86_64' && grep -qx dnsmasq '$REPO/iso/packages.x86_64'"
check "hotspot may run without a password" grep -q 'mkos-hotspot' "$REPO/iso/airootfs/etc/sudoers.d/mkos-nopasswd"
check "firewall lets hotspot devices get addresses" grep -q 'iifname "mkosap0" udp dport { 53, 67 } accept' "$B/mkos-harden"

GT="$REPO/iso/airootfs/usr/share/mkos/grub-theme"
theme_complete() {   # every picture and font the boot menu names is really there
    local f
    for f in $(grep -oE '[a-z0-9_*-]+\.png' "$GT/theme.txt" | sort -u); do
        compgen -G "$GT/$f" >/dev/null || return 1
    done
    while read -r f; do grep -qa -- "$f" "$GT"/*.pf2 || return 1; done \
        < <(grep -oE '"MKOS [0-9]+"' "$GT/theme.txt" | tr -d '"' | sort -u)
}
check "the boot menu theme has all its parts" theme_complete
check "installer sets the boot menu theme" grep -q "GRUB_THEME=\"/boot/grub/themes/mkos/theme.txt\"" "$B/mkos-install-engine"
check "updater takes the theme back if the menu fails" bash -c "grep -A2 'themes/mkos/theme.txt\"' '$B/mkos-update' | grep -q 'safe_grub_mkconfig || as_root cp -a /etc/default/grub.mkos-prev'"
check "gestures and window looks load with the desktop" grep -q 'require, "mkos-options"' "$REPO/desktop/hypr/hyprland.lua"

printf '\n\033[1m%d passed, %d failed\033[0m\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
