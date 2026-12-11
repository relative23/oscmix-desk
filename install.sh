#!/usr/bin/env bash
# oscmix-desk installer.
#
# Everything is installed per-user (~/.local, ~/.config); root is needed
# for the udev hotplug rule, the resume hook and system service, and the
# tmpfiles.d entry that creates the shared lock directory. Existing files
# are backed up before being replaced, an existing routing.conf is never
# touched.
set -euo pipefail

# Every path below hangs off HOME. An empty one would install into /.local
# and /.config, a relative one the working directory's, and `set -u`
# catches neither.
case "${HOME:-}" in
    /*) ;;
    *)  echo "install.sh: HOME must be an absolute path, not '${HOME:-}'" >&2
        exit 2 ;;
esac

OSCMIX_REPO="${OSCMIX_REPO:-https://github.com/michaelforney/oscmix}"
# Pinned to a commit, not a branch. oscmix is the component that actually
# talks to the hardware. Measurements name this upstream revision AND
# the versioned patch series; a changed series needs its own qualification.
# The manifest must pin the same commit; unqualified ref overrides are refused.
OSCMIX_REF="${OSCMIX_REF:-89ed835ecf8118a21d1d451be7d71944fa5ec384}"
USB_VENDOR="2a39"
USB_PRODUCT="3fd9"

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="$PROJECT_DIR/build/oscmix"
BIN_DIR="$HOME/.local/bin"
LIB_DIR="$HOME/.local/lib/oscmix-desk"
# Where this project installed itself before it was renamed. An upgrade
# would otherwise leave a complete second copy of the package behind, a
# version nobody chose, beside the one the entry points load. Removed by
# both scripts.
LEGACY_LIB_DIR="$HOME/.local/lib/oscmix-autostart"

# A base directory that is not absolute is invalid and ignored: the XDG
# specification's rule, and the session's since 0.6.10, which would
# otherwise read another routing.conf than the one
# installed here.
xdg_base() {
    case "$1" in
        /*) printf '%s\n' "$1" ;;
        *)  printf '%s\n' "$2" ;;
    esac
}
CONFIG_HOME="$(xdg_base "${XDG_CONFIG_HOME:-}" "$HOME/.config")"
CONFIG_DIR="$CONFIG_HOME/oscmix"
DATA_DIR="$(xdg_base "${XDG_DATA_HOME:-}" "$HOME/.local/share")"
UNIT_DIR="$CONFIG_HOME/systemd/user"
CACHE_DIR="$(xdg_base "${XDG_CACHE_HOME:-}" "$HOME/.cache")/oscmix-desk"
# The pins of the toolkit's wheel; overridable for the test suite only,
# which installs a small stand-in wheel of its own.
SLINT_PINS="${OSCMIX_SLINT_PINS:-$PROJECT_DIR/packaging/slint-wheels.json}"
# Overridable for the test suite only, which must never reach the real
# files -- as root, $SUDO is empty and the install would be real.
UDEV_RULE="${OSCMIX_UDEV_RULE:-/etc/udev/rules.d/90-rme-fireface.rules}"
SLEEP_HOOK="${OSCMIX_SLEEP_HOOK:-/usr/lib/systemd/system-sleep/oscmix}"
RESUME_UNIT="${OSCMIX_RESUME_UNIT:-/usr/lib/systemd/system/oscmix-resume.service}"
TMPFILES_CONF="${OSCMIX_TMPFILES_CONF:-/usr/lib/tmpfiles.d/oscmix-desk.conf}"

DO_BUILD=1
DO_UDEV=1
CHECK_ONLY=0
MANUAL=0
ENABLE=0
DISABLE=0
PREFLIGHT_ARGS=()
WITH_APP=1
SLINT_WHEEL=""

usage() {
    cat <<'EOF'
usage: ./install.sh [options]

options:
  --check      report prerequisites and destinations without changing files
  --enable     enable automatic operation and start if the device is attached;
               first review routing.conf and inspect --dry-run
  --disable    stop and disable automatic operation; keep installed files
               and block hotplug starts without building or reinstalling
  --manual     install for foreground use without a systemd user manager
  --no-build   skip building oscmix (use already installed binaries)
  --without-app  leave the desktop app out
  --slint-wheel FILE
               the Slint wheel packaging/slint-wheels.json pins for this
               machine, as a file; without it the installer downloads it
               from PyPI once and keeps it in ~/.cache/oscmix-desk
  --no-udev    skip the root steps: the udev rule (no hotplug autostart),
               resume integration (no reconcile after suspend) and the
               shared lock directory (the lock falls back to the
               per-user runtime directory)
  -h, --help   show this help

environment:
  OSCMIX_REPO  oscmix git repository (default: upstream on GitHub)
  OSCMIX_REF   must match the full commit in patches/backend-series.json
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --check) CHECK_ONLY=1 ;;
        --enable) ENABLE=1; PREFLIGHT_ARGS+=(--enable) ;;
        --disable) DISABLE=1; PREFLIGHT_ARGS+=(--disable) ;;
        --manual) MANUAL=1; PREFLIGHT_ARGS+=(--manual) ;;
        --no-build) DO_BUILD=0; PREFLIGHT_ARGS+=(--no-build) ;;
        --no-udev) DO_UDEV=0 ;;
        --without-app) WITH_APP=0 ;;
        --slint-wheel)
            [ $# -ge 2 ] && [ -n "$2" ] || { echo "install.sh: --slint-wheel needs a file" >&2; exit 2; }
            SLINT_WHEEL="$(realpath -- "$2")"; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "install.sh: unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

if [ "$MANUAL" = 1 ] && [ "$ENABLE" = 1 ]; then
    echo "install.sh: --manual and --enable cannot be combined" >&2
    exit 2
fi
if [ "$DISABLE" = 1 ] && { [ "$MANUAL" = 1 ] || [ "$ENABLE" = 1 ]; }; then
    echo "install.sh: --disable cannot be combined with --manual or --enable" >&2
    exit 2
fi

info() { printf '\033[1;34m::\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mwarning:\033[0m %s\n' "$*" >&2; }
fail() { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }

# Install a file, keeping a timestamped backup if the target differs.
# One backup per file: until 0.8.1 every upgrade added one and none went.
install_file() {
    local mode="$1" src="$2" dst="$3"
    if [ -e "$dst" ] && ! cmp -s "$src" "$dst"; then
        local backup older
        backup="$dst.bak.$(date +%Y%m%d-%H%M%S)"
        cp -p "$dst" "$backup" || return 1
        info "backed up $dst -> $backup"
        for older in "$dst".bak.*; do
            if [ "$older" != "$backup" ] && [ -f "$older" ]; then
                rm -f "$older" || return 1
            fi
        done
    fi
    install -D -m "$mode" "$src" "$dst"
}

# shellcheck source=scripts/install-payload.sh
source "$PROJECT_DIR/scripts/install-payload.sh"

require() {
    command -v "$1" >/dev/null 2>&1 || fail "missing dependency: $1 ($2)"
}

# The user manager belongs to the login session, not to an overridden
# HOME. A scratch installation must not stop or restart the real desk.
manages_this_home() {
    local environment session_home session_config
    environment="$(systemctl --user show-environment 2>/dev/null)" || return 1
    session_home="$(printf '%s\n' "$environment" | sed -n 's/^HOME=//p')"
    session_config="$(printf '%s\n' "$environment" | sed -n 's/^XDG_CONFIG_HOME=//p')"
    session_config="$(xdg_base "$session_config" "$session_home/.config")"
    [ "$session_home" = "$HOME" ] && [ "$session_config" = "$CONFIG_HOME" ]
}

has_activation_guard() {
    [ -f "$UNIT_DIR/oscmix.service" ] \
        && grep -Fxq 'ConditionPathExists=%E/oscmix/service-allowed' "$UNIT_DIR/oscmix.service"
}

activation_guard_is_effective() {
    # A custom ConditionPathExists= can reset earlier conditions. Only
    # the Unit section counts, and a guard after the last reset is needed.
    awk '
        /^[[:blank:]]*\[/ { section = $0; gsub(/[[:blank:]]/, "", section) }
        section == "[Unit]" && /^[[:blank:]]*ConditionPathExists[[:blank:]]*=/ {
            value = $0
            sub(/^[^=]*=[[:blank:]]*/, "", value)
            sub(/[[:blank:]]*$/, "", value)
            if (value == "") guarded = 0
            if (value == "%E/oscmix/service-allowed") guarded = 1
        }
        END { exit !guarded }
    ' "$UNIT_DIR/oscmix.service"
}

# --------------------------------------------------------------------------
# Preflight checks
# --------------------------------------------------------------------------

require python3 "needed by oscmix-session"
python3 "$PROJECT_DIR/scripts/install-preflight.py" "${PREFLIGHT_ARGS[@]}" \
    || fail "preflight failed; see the missing prerequisites above"
[ "$CHECK_ONLY" = 0 ] || exit 0

HAS_MANAGER=0
if command -v systemctl >/dev/null 2>&1 \
    && systemctl --user show-environment >/dev/null 2>&1; then
    HAS_MANAGER=1
fi
if [ "$ENABLE" = 1 ] && { [ "$HAS_MANAGER" = 0 ] || ! manages_this_home; }; then
    fail "--enable needs the systemd user manager for $HOME; no files changed"
fi
if [ "$DISABLE" = 1 ] && { [ "$HAS_MANAGER" = 0 ] || ! manages_this_home; }; then
    fail "--disable needs the systemd user manager for $HOME; no files changed"
fi
if [ "$HAS_MANAGER" = 0 ]; then
    MANUAL=1
fi
if [ "$HAS_MANAGER" = 1 ] && [ "$MANUAL" = 0 ] && ! manages_this_home; then
    fail "systemd's user manager must match HOME and XDG_CONFIG_HOME; no files changed"
fi
# The manual path still shares the per-user runtime with any user unit.
if [ "$HAS_MANAGER" = 1 ] && ! manages_this_home \
    && systemctl --user show-environment 2>/dev/null | sed -n 's/^HOME=//p' | grep -Fxq "$HOME"; then
    fail "systemd's user manager uses another XDG_CONFIG_HOME; no files changed"
fi
WAS_ACTIVE=0
WAS_ENABLED=0
HAD_ACTIVATION_GUARD=0
if has_activation_guard; then
    HAD_ACTIVATION_GUARD=1
fi
if [ "$HAS_MANAGER" = 1 ] && manages_this_home; then
    systemctl --user is-active --quiet oscmix.service && WAS_ACTIVE=1
    systemctl --user is-enabled --quiet oscmix.service && WAS_ENABLED=1
fi
if [ "$MANUAL" = 1 ] && { [ "$WAS_ACTIVE" = 1 ] || [ "$WAS_ENABLED" = 1 ] \
    || [ -e "$CONFIG_DIR/service-allowed" ] \
    || { [ -e "$UNIT_DIR/oscmix.service" ] && ! activation_guard_is_effective; }; }; then
    fail "an automatic oscmix.service exists; stop and disable it with ./install.sh --disable before choosing --manual"
fi

# Hold this through the build too: two installers for the same home
# must not replace its binaries or shared build checkout concurrently.
require flock "to serialise installation"
mkdir -p "$LIB_DIR"
exec 9>"$LIB_DIR/.install.lock"
flock -n 9 || fail "another installer is using $LIB_DIR"
HAD_ACTIVATION_GUARD=0
has_activation_guard && HAD_ACTIVATION_GUARD=1
if [ -f /etc/oscmix-desk/service.json ]; then
    # Recheck under the source-install lock. maintenance-finish takes the same
    # lock, so a preflight/activation race cannot replace a running host desk.
    python3 "$PROJECT_DIR/scripts/install-preflight.py" "${PREFLIGHT_ARGS[@]}"
fi

if [ "$DISABLE" = 1 ]; then
    source_unit="$UNIT_DIR/oscmix.service"
    [ -f "$source_unit" ] && [ ! -L "$source_unit" ] \
        || fail "--disable needs an installed source service unit; no service changed"
    if ! activation_guard_is_effective; then
        # Retain custom contents while gating pre-0.9 units and units
        # whose existing guard was reset before removing permission.
        unit_stage="$(mktemp "$LIB_DIR/.unit.XXXXXX")"
        # Append a Unit section: an earlier custom condition reset must
        # not clear the new guard. Repeated sections are merged by systemd.
        if ! { cat "$source_unit" && printf '\n[Unit]\nConditionPathExists=%%E/oscmix/service-allowed\n'; } \
            > "$unit_stage" \
            || ! install_file 644 "$unit_stage" "$source_unit"; then
            rm -f "$unit_stage"
            fail "could not add the source service opt-in condition; no service changed"
        fi
        rm -f "$unit_stage"
    fi
    systemctl --user daemon-reload || fail "could not reload the source service opt-in condition"
    rm -f "$CONFIG_DIR/service-allowed" || fail "could not remove the service opt-in"
    systemctl --user stop oscmix.service \
        || fail "automatic starts are blocked, but oscmix.service could not be stopped"
    systemctl --user disable --quiet oscmix.service \
        || fail "service stopped and opt-in removed, but its enable links could not be removed"
    info "automatic operation disabled; installed files and desk configuration are kept"
    exit 0
fi

# --------------------------------------------------------------------------
# Build oscmix (backend and alsaseqio bridge)
# --------------------------------------------------------------------------

if [ "$DO_BUILD" = 1 ]; then
    require git "to fetch oscmix"
    require make "to build oscmix"
    require cc "to build oscmix (install gcc or clang)"
    require pkg-config "to build oscmix"
    pkg-config --exists alsa \
        || fail "ALSA development files missing (Debian/Ubuntu: libasound2-dev, Fedora: alsa-lib-devel, Arch: alsa-lib)"

    # Keep an existing upstream checkout untouched, including local work.
    # Only its object database is used; compilation takes a fresh archive
    # with the required, hash-checked patch series applied.
    UPSTREAM_DIR="$BUILD_DIR"
    if [ ! -d "$UPSTREAM_DIR/.git" ]; then
        [ ! -e "$UPSTREAM_DIR" ] || fail "upstream path exists without a git checkout: $UPSTREAM_DIR"
        mkdir -p "$UPSTREAM_DIR"
        git -C "$UPSTREAM_DIR" init --quiet
    fi
    if ! git -C "$UPSTREAM_DIR" cat-file -e "$OSCMIX_REF^{commit}" 2>/dev/null; then
        info "fetching pinned oscmix source from $OSCMIX_REPO"
        git -C "$UPSTREAM_DIR" fetch --quiet --depth 1 "$OSCMIX_REPO" "$OSCMIX_REF" \
            || git -C "$UPSTREAM_DIR" fetch --quiet "$OSCMIX_REPO"
    fi
    BUILD_DIR="$(mktemp -d "$PROJECT_DIR/build/coordinated.XXXXXX")"
    python3 "$PROJECT_DIR/scripts/prepare-backend.py" \
        --upstream "$UPSTREAM_DIR" --destination "$BUILD_DIR"
    info "prepared exact coordinated backend source at $BUILD_DIR"

    info "building oscmix"
    # Build what this product installs: the backend and the bridge.
    # Upstream's `all` also builds alsarawio, an unused transport requiring
    # Linux kernel development headers on musl distributions, and with GTK's
    # development files its GTK mixer, which oscmix-desk no longer installs.
    # Without a command-line CC, make defaults to c99, absent on e.g.
    # openSUSE Leap 16.
    make -C "$BUILD_DIR" "CC=${CC:-cc -std=c11}" GTK=n oscmix alsaseqio >/dev/null

    python3 "$PROJECT_DIR/scripts/prepare-backend.py" --verify \
        "$BUILD_DIR/oscmix" "$BUILD_DIR/alsaseqio"
else
    info "skipping build (--no-build); preflight checked the installed backend series"
fi

# Prepare the complete Python package before stopping the service or
# replacing any installed code. A failed copy used to leave half a
# package behind. The lock serialises installers for this installation.
RUNTIME_PREVIOUS="$LIB_DIR/oscmix_desk.previous"
if [ ! -e "$LIB_DIR/oscmix_desk" ] && [ -d "$RUNTIME_PREVIOUS" ]; then
    mv "$RUNTIME_PREVIOUS" "$LIB_DIR/oscmix_desk"
fi
RUNTIME_STAGE="$(mktemp -d "$LIB_DIR/.stage.XXXXXX")"
STOPPED_SERVICE=0
finish_install() {
    local status=$?
    if [ ! -e "$LIB_DIR/oscmix_desk" ] && [ -d "$RUNTIME_PREVIOUS" ]; then
        mv "$RUNTIME_PREVIOUS" "$LIB_DIR/oscmix_desk"
    fi
    [ ! -d "$RUNTIME_STAGE" ] || rm -rf "$RUNTIME_STAGE"
    if [ "$status" -ne 0 ] && [ "$STOPPED_SERVICE" = 1 ]; then
        warn "installation incomplete; the service remains stopped."
        warn "Rerun install.sh from the chosen release before starting it."
    fi
    return "$status"
}
trap finish_install EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
payload_runtime "$PROJECT_DIR" "$RUNTIME_STAGE"
if [ "$WAS_ACTIVE" = 1 ]; then
    info "stopping the service before replacing installed code"
    systemctl --user stop oscmix.service || fail "could not stop oscmix.service"
    STOPPED_SERVICE=1
fi

if [ "$DO_BUILD" = 1 ]; then
    payload_backend "$BUILD_DIR" "$BIN_DIR" "$DATA_DIR"
fi

# --------------------------------------------------------------------------
if [ -d "$LEGACY_LIB_DIR" ]; then
    info "removing the pre-rename install at $LEGACY_LIB_DIR"
    rm -rf "$LEGACY_LIB_DIR"
fi

# A pre-rename install put root-owned binaries in /usr/local/bin. The
# session prefers $BIN_DIR since the 2026-08-26 shadowing incident, but
# a stale copy is still a trap for manual PATH use -- say so instead of
# silently coexisting.
for tool in oscmix alsaseqio; do
    if [ -x "/usr/local/bin/$tool" ] && [ -e "$BIN_DIR/$tool" ]         && ! cmp -s "/usr/local/bin/$tool" "$BIN_DIR/$tool"; then
        warn "stale $tool in /usr/local/bin differs from $BIN_DIR/$tool; remove it: sudo rm /usr/local/bin/$tool"
    fi
done

# Install oscmix-desk components
# --------------------------------------------------------------------------

# The runtime package sits next to the entry point, which locates it as
# <bin>/../lib/oscmix-desk. Stale modules from an earlier version
# would be importable and silently win, so the directory is replaced
# wholesale rather than merged into.
info "installing the runtime package to $LIB_DIR"
rm -rf "$RUNTIME_PREVIOUS"
if [ -e "$LIB_DIR/oscmix_desk" ]; then
    mv "$LIB_DIR/oscmix_desk" "$RUNTIME_PREVIOUS"
fi
mv "$RUNTIME_STAGE" "$LIB_DIR/oscmix_desk"

info "installing scripts to $BIN_DIR"
payload_entry_points "$PROJECT_DIR" "$BIN_DIR"

# Releases up to 0.10.2 installed the upstream GTK mixer, its launcher and
# its menu entry here. The launcher belongs to the code just replaced and
# no longer starts, and nothing else would hand the mixer its backend: an
# entry left in the menu would lead nowhere. Its icon is the desktop app's
# now, which the app's step below puts in place or takes away.
FORMER_MIXER=("$BIN_DIR/oscmix-launch"
              "$BIN_DIR/oscmix-gtk"
              "$DATA_DIR/applications/oscmix-gtk.desktop"
              "$DATA_DIR/glib-2.0/schemas/oscmix.gschema.xml")
HAD_MIXER=0
for former in "${FORMER_MIXER[@]}"; do
    if [ -e "$former" ] || [ -L "$former" ]; then
        HAD_MIXER=1
        # With the installer's backups of it, as the uninstaller does.
        rm -f "$former" "$former".bak.*
    fi
done
if [ "$HAD_MIXER" = 1 ]; then
    info "removed the GTK mixer of an earlier release, its launcher and its menu entry"
    # The caches that release's installer made of them follow: the compiled
    # schemas, the menu's list and the icon theme's cache. What these tools
    # say of an emptied folder is not the installer's to pass on.
    if command -v glib-compile-schemas >/dev/null 2>&1 \
        && [ -d "$DATA_DIR/glib-2.0/schemas" ]; then
        glib-compile-schemas "$DATA_DIR/glib-2.0/schemas" >/dev/null 2>&1 || true
    fi
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$DATA_DIR/applications" >/dev/null 2>&1 || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1 \
        && [ -d "$DATA_DIR/icons/hicolor" ]; then
        # Forced: left to itself the tool does not always make a cache anew
        # after a file further down was removed (seen with GTK 3.24.49).
        gtk-update-icon-cache -q -t -f "$DATA_DIR/icons/hicolor" >/dev/null 2>&1 || true
    fi
fi

if [ ! -e "$CONFIG_DIR/routing.conf" ]; then
    info "installing default config to $CONFIG_DIR/routing.conf"
    install -D -m 644 "$PROJECT_DIR/config/routing.conf.example" \
        "$CONFIG_DIR/routing.conf"
else
    info "keeping existing $CONFIG_DIR/routing.conf"
fi
install -D -m 644 "$PROJECT_DIR/config/routing.conf.example" \
    "$CONFIG_DIR/routing.conf.example"

# No lock file to create: the lock lives in /run/oscmix-desk, which the
# root step below creates through tmpfiles.d, or in the
# per-user runtime directory the unit creates itself. A lock file left by
# an older install beside the config is harmless and stays.


# systemd's user instance belongs to the login session, not to $HOME. It
# reads units from the *session's* home whatever HOME this script was
# given, so an install into a scratch home would enable and restart the
# real user's oscmix.service -- and report "backend is running" about a
# service that is not the one just installed.
#
# `systemctl --user show-environment` reports the session's own HOME, so
# both the home and configuration base must match. Missing identity is
# not evidence that the manager belongs to this installation.
if [ "$MANUAL" = 0 ]; then
    info "installing systemd user service"
    install_file 644 "$PROJECT_DIR/systemd/oscmix.service" "$UNIT_DIR/oscmix.service"
    if manages_this_home; then
        # Adopt the previous state only once, from a pre-0.9 source unit.
        # An absent opt-in on a guarded unit is an explicit refusal, even
        # if an interrupted --disable left the enable links behind.
        if [ "$ENABLE" = 1 ] || { [ "$HAD_ACTIVATION_GUARD" = 0 ] \
            && { [ "$WAS_ACTIVE" = 1 ] || [ "$WAS_ENABLED" = 1 ]; }; }; then
            printf '%s\n' 'Allowed by install.sh; remove with ./install.sh --disable' \
                > "$CONFIG_DIR/service-allowed"
        fi
        systemctl --user daemon-reload
        if [ "$ENABLE" = 1 ]; then
            systemctl --user enable --quiet oscmix.service
        fi
    else
        warn "unit installed but not enabled: systemd's user instance serves a"
        warn "different home than $HOME. Run --enable from the intended session."
    fi
else
    info "manual foreground installation; no systemd service installed or enabled"
fi

# --------------------------------------------------------------------------
# The steps that need root: the udev rule, resume integration, and the
# shared lock directory
# --------------------------------------------------------------------------

if [ "$DO_UDEV" = 1 ]; then
    if SUDO=""; [ "$(id -u)" != 0 ]; then SUDO="sudo"; fi
    # SYSTEMD_USER_WANTS can start even a disabled unit. Installing and
    # triggering this rule on a fresh install would therefore write the
    # example desk before its owner had asked for a first apply.
    if [ "$MANUAL" = 0 ] && [ -e "$CONFIG_DIR/service-allowed" ] \
        && { [ "$ENABLE" = 1 ] || [ "$WAS_ENABLED" = 1 ]; }; then
    info "installing udev rule (needs root)"
    if $SUDO install -m 644 "$PROJECT_DIR/udev/90-rme-fireface.rules" "$UDEV_RULE" \
        && $SUDO udevadm control --reload-rules; then
        # Apply the ASM4242 host-controller runtime-PM workaround now; the
        # rule will apply automatically on subsequent boots.
        if [ "$ENABLE" = 1 ] || [ "$WAS_ACTIVE" = 1 ]; then
            $SUDO udevadm trigger --subsystem-match=pci \
                --attr-match="vendor=0x1b21" \
                --attr-match="device=0x2426" --action=add 2>/dev/null || true
            $SUDO udevadm trigger --subsystem-match=usb \
                --attr-match="idVendor=$USB_VENDOR" \
                --attr-match="idProduct=$USB_PRODUCT" --action=add 2>/dev/null || true
        fi
    else
        warn "could not install $UDEV_RULE -- hotplug autostart is disabled."
        warn "To finish manually:"
        warn "  sudo install -m 644 udev/90-rme-fireface.rules $UDEV_RULE"
        warn "  sudo udevadm control --reload-rules"
    fi

    # Install the ordered system service before its queueing hook. The
    # hook cannot talk to user managers while systemd keeps them frozen.
    # daemon-reload loads the definition; it starts neither helper nor desk.
    if [ -d "$(dirname "$SLEEP_HOOK")" ] && [ -d "$(dirname "$RESUME_UNIT")" ]; then
        if $SUDO install -m 644 "$PROJECT_DIR/systemd/oscmix-resume.service" "$RESUME_UNIT" \
            && $SUDO systemctl daemon-reload \
            && $SUDO install -m 755 "$PROJECT_DIR/systemd/system-sleep/oscmix" \
            "$SLEEP_HOOK"; then
            info "installed resume integration: $SLEEP_HOOK and $RESUME_UNIT"
        else
            warn "resume integration is incomplete. To finish manually:"
            warn "  sudo install -m 644 systemd/oscmix-resume.service $RESUME_UNIT"
            warn "  sudo systemctl daemon-reload"
            warn "  sudo install -m 755 systemd/system-sleep/oscmix $SLEEP_HOOK"
        fi
    else
        warn "systemd integration directories missing; skipping resume integration"
    fi
    else
        info "hotplug and resume activation deferred; use --enable after reviewing the desk"
    fi

    # The lock directory every writer of an interface shares. Without
    # it the path falls back to $XDG_RUNTIME_DIR, which sudo, cron and a
    # bare ssh command do not have -- and a writer that computes a
    # different path does not contend with the holder.
    info "installing the shared lock directory (needs root)"
    if command -v systemd-tmpfiles >/dev/null 2>&1 \
        && $SUDO install -m 644 "$PROJECT_DIR/systemd/tmpfiles.d/oscmix-desk.conf" \
            "$TMPFILES_CONF" \
        && $SUDO systemd-tmpfiles --create "$TMPFILES_CONF"; then
        info "lock directory: /run/oscmix-desk (group audio)"
        # Only members of `audio` can take the lock; everyone else is
        # refused, the unit included.
        if ! id -nG "$(id -un)" | tr ' ' '\n' | grep -qx audio; then
            warn "$(id -un) is not in the group audio, so it cannot take the"
            warn "device lock and every start and switch will be refused:"
            warn "  sudo usermod -aG audio $(id -un)"
            warn "then log out of every session, or reboot, so the user"
            warn "manager starts again with the new group"
        fi
    else
        warn "shared locks were not provisioned. Before live use, create the"
        warn "audio group if absent, add the intended operator to it, and run:"
        warn "  sudo install -d -o root -g audio -m 3770 /run/oscmix-desk"
        warn "Arrange that directory creation on every boot (see docs/INSTALLATION.md)."
        warn "Without it, locking is per user and does not exclude other users."
    fi
else
    info "skipping the root steps (--no-udev): no hotplug autostart, no"
    info "reconcile after resume, and the device lock falls back to the"
    info "per-user runtime directory"
fi

# --------------------------------------------------------------------------
# Start now if the device is already connected
# --------------------------------------------------------------------------

device_present() {
    local dev
    for dev in "${OSCMIX_SYSFS_USB:-/sys/bus/usb/devices}"/*; do
        [ -f "$dev/idVendor" ] || continue
        [ "$(cat "$dev/idVendor")" = "$USB_VENDOR" ] \
            && [ "$(cat "$dev/idProduct")" = "$USB_PRODUCT" ] && return 0
    done
    return 1
}

if [ "$MANUAL" = 1 ]; then
    info "inspect the desk with oscmix-session --dry-run, then start oscmix-session in a terminal"
elif device_present && ! manages_this_home; then
    info "Fireface detected, but not restarting the backend: systemd's user"
    info "instance serves a different home than $HOME"
elif { [ "$WAS_ACTIVE" = 1 ] && [ -e "$CONFIG_DIR/service-allowed" ]; } \
    || { [ "$ENABLE" = 1 ] && device_present; }; then
    info "Fireface detected; (re)starting backend"
    # Under set -e a failed start job would end the installer here, before
    # the lines that say what to do about it.
    systemctl --user restart oscmix.service || true
    sleep 2
    if systemctl --user is-active --quiet oscmix.service; then
        info "backend is running"
    else
        warn "backend did not start; check: journalctl --user -u oscmix.service"
    fi
elif [ "$ENABLE" = 1 ]; then
    info "Fireface not connected; the backend will start automatically on plug-in"
elif [ "$WAS_ENABLED" = 1 ] && [ -e "$CONFIG_DIR/service-allowed" ]; then
    info "automatic startup remains enabled; the previously stopped service remains stopped"
else
    info "files installed; automatic operation has not been enabled"
    info "review $CONFIG_DIR/routing.conf and run: $BIN_DIR/oscmix-session --dry-run"
    info "then enable explicitly: ./install.sh --no-build --enable"
fi

case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) warn "$BIN_DIR is not in your PATH" ;;
esac

# Earlier builds are not what is installed now, and a measurement needs
# the build of the running binary, which is this one. A build another
# installer is still writing has changed within the hour and stays.
if [ "$DO_BUILD" = 1 ]; then
    now="$(date +%s)"
    for older in "$PROJECT_DIR"/build/coordinated.*; do
        if [ ! -d "$older" ] || [ "$older" = "$BUILD_DIR" ]; then
            continue
        fi
        changed="$(stat -c %Y "$older" 2>/dev/null)" || continue
        if [ $((now - changed)) -gt 3600 ]; then
            rm -rf -- "$older"
        fi
    done
fi

# The desktop app comes last: without it the service is whole, and a wheel
# that cannot be had leaves everything else installed.
APP=(python3 "$PROJECT_DIR/scripts/install-app.py" --lib-dir "$LIB_DIR" --bin-dir "$BIN_DIR"
     --data-dir "$DATA_DIR" --cache-dir "$CACHE_DIR" --pins "$SLINT_PINS")
APP_FAILED=0
if [ "$WITH_APP" = 0 ]; then
    "${APP[@]}" --remove
else
    info "installing the desktop app to $LIB_DIR"
    if ! "${APP[@]}" ${SLINT_WHEEL:+--slint-wheel "$SLINT_WHEEL"}; then
        APP_FAILED=1
        warn "the desktop app was not installed; give the pinned wheel with"
        warn "--slint-wheel FILE, or leave the app out with --without-app"
    fi
fi

info "installation complete."
if [ "$WITH_APP" = 1 ] && [ "$APP_FAILED" = 0 ]; then
    info "The mixer window: \"oscmix-desk\" in the menu, or $BIN_DIR/oscmix-desk-app"
else
    info "The mixer window is the desktop app: the package oscmix-desk-app, this"
    info "installer without --without-app, or bin/oscmix-desk-app of this checkout."
fi
info "Routing config: $CONFIG_DIR/routing.conf"
rm -rf "$RUNTIME_PREVIOUS"
[ "$APP_FAILED" = 0 ] || exit 1
