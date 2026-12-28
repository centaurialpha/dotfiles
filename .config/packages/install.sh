#!/usr/bin/env bash
# Install packages for this machine: base, desktop, extra, dev plus <machine>.txt
# Usage: install.sh [--minimal] [--work] [machine]   (--minimal skips extra and dev, --work adds work.txt, machine autodetected from DMI when omitted)
set -euo pipefail

dir=$(dirname "$(readlink -f "$0")")

detect_machine() {
    local vendor product
    vendor=$(cat /sys/class/dmi/id/sys_vendor)
    product=$(cat /sys/class/dmi/id/product_version /sys/class/dmi/id/product_name)
    case "$vendor $product" in
        *ASUSTeK*) echo asus ;;
        *ThinkPad*) echo thinkpad ;;
        *Micro-Star*) echo msi ;;
        *) echo unknown ;;
    esac
}

install_paru() {
    command -v paru >/dev/null && return
    sudo pacman -S --needed --noconfirm base-devel git
    local tmp
    tmp=$(mktemp -d)
    git clone https://aur.archlinux.org/paru-bin.git "$tmp/paru-bin"
    (cd "$tmp/paru-bin" && makepkg -si --noconfirm)
    rm -rf "$tmp"
}

add_pritunl_repo() {
    grep -q '^\[pritunl\]' /etc/pacman.conf && return
    local key=7568D9BB55FF9E5287D586017AE645C0CF8E292A
    sudo pacman-key --keyserver hkp://keyserver.ubuntu.com -r "$key"
    sudo pacman-key --lsign-key "$key"
    printf '\n[pritunl]\nServer = https://repo.pritunl.com/unstable/pacman\n' | sudo tee -a /etc/pacman.conf >/dev/null
}

pin_xcffib() {
    grep -qE '^IgnorePkg.*python-xcffib' /etc/pacman.conf && return
    sudo pacman -Sy --noconfirm
    sudo pacman -U --noconfirm https://archive.archlinux.org/packages/p/python-xcffib/python-xcffib-1.10.0-1-any.pkg.tar.zst
    sudo sed -i '0,/^\[options\]/s//[options]\nIgnorePkg = python-xcffib/' /etc/pacman.conf
}

minimal=false
work=false
while [[ ${1:-} == --* ]]; do
    case "$1" in
        --minimal) minimal=true ;;
        --work) work=true ;;
        *) echo "unknown option: $1" >&2; exit 1 ;;
    esac
    shift
done

machine=${1:-$(detect_machine)}
[[ "$machine" == asus ]] && work=true
echo "machine: $machine, work: $work"

lists=("$dir/base.txt" "$dir/desktop.txt")
$minimal || lists+=("$dir/extra.txt" "$dir/dev.txt")
[[ -f "$dir/$machine.txt" ]] && lists+=("$dir/$machine.txt")

$work && lists+=("$dir/work.txt")

$work && add_pritunl_repo
pin_xcffib
install_paru

grep -hvE '^\s*(#|$)' "${lists[@]}" | sort -u | paru -Syu --needed -

sudo systemctl enable dhcpcd iwd bluetooth tlp tlp-pd sshd systemd-timesyncd tailscaled paccache.timer

$work && sudo systemctl enable pritunl-client
sudo install -Dm644 "$dir/30-touchpad.conf" /etc/X11/xorg.conf.d/30-touchpad.conf

if pacman -Q docker &>/dev/null; then
    sudo usermod -aG docker "$USER"
    sudo install -Dm644 "$dir/49-docker.rules" /etc/polkit-1/rules.d/49-docker.rules
fi

uv tool install ruff
uv tool install ty

fish_path=$(command -v fish)
[[ "$(getent passwd "$USER" | cut -d: -f7)" == "$fish_path" ]] || chsh -s "$fish_path"
