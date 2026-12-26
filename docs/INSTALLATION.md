# Installation and package recovery

Use the instructions for the version you downloaded; 0.7.0/0.7.1 installers do not have the `--check`,
`--manual`, `--enable` or `oscmix-setup` interface.

The common runtime needs Python 3.12 or newer and the pinned `oscmix` C
backend. It has no third-party Python dependencies. `pip` alone does not
provide ALSA, udev, the shared device-lock directory or service integration,
so native packages and a source installer are the whole-product paths.

## Source installation

Download a versioned source archive, verify its SHA-256 manifest and GitHub
attestation, and unpack it into a directory owned by your audio user.
Build and install as that user, not with `sudo ./install.sh`.

```sh
./install.sh --check
./install.sh
~/.local/bin/oscmix-session --dry-run --timeout 0
```

Preflight reports missing commands, ALSA headers, writable destinations,
backend revision, installed version, permissions and available service
integration. An absent interface does not prevent offline installation.
Package-manager hints cover the tested distribution families; other systems
receive the required capabilities without guessed package names.

The installer prepares the exact upstream commit and hash-checked patches
from `patches/backend-series.json` in a fresh build directory. An existing
`build/oscmix` checkout supplies Git objects; its working files are preserved.
Backend and ALSA bridge identify the same exact patch series before
installation. `--no-build` accepts only that series. An unmodified upstream or
0.7.3 executable is incompatible. Build both together when upgrading. Changing
`OSCMIX_REF` alone cannot bypass this contract.

The source record is installed at
`$XDG_DATA_HOME/oscmix-desk/backend-source.json` (normally under
`~/.local/share`), or `/usr/share/oscmix-desk/backend-source.json` for native
packages. Each binary's `--desk-build-id` prints the series digest without
opening ALSA, a device or a display. This identity check is not a hardware
measurement or a signature on the executable.

Review `~/.config/oscmix/routing.conf`, or the corresponding absolute
`XDG_CONFIG_HOME` path. Choose your device and routes deliberately. The first
installation copies files without starting a mixer, triggering hotplug or
installing automatic resume activation. To opt into automatic operation:

```sh
./install.sh --no-build --enable
```

This can write to a connected interface. The systemd user manager must use
the same `HOME` and effective `XDG_CONFIG_HOME`. Do not redirect those
variables to another desk while operating its service. Upgrading from an
older source installation adopts its previous active/enabled state: an active
service is stopped before replacement and restarted afterward; a stopped
service remains stopped.

From 0.9.0 the source unit, like the native unit, also requires the per-user
`oscmix/service-allowed` file under the effective `XDG_CONFIG_HOME`. Every
unit start, including hotplug and a direct `systemctl --user start`, needs
this opt-in. To return to an installed desk without automatic operation:

```sh
./install.sh --check --disable
./install.sh --disable
```

This stops and disables the user service and removes its opt-in. It does not
build or replace the runtime and works even if the backend binaries are
missing. Configs, profiles, selection markers and host integration files
remain. No root operation is needed. An old source unit receives the opt-in
condition, with its custom contents retained and backed up, before permission
is removed. The user manager must belong to the same home and config base.
Custom service drop-ins still need review, as they can override unit conditions.

Later upgrades preserve this opt-in state. Once a guarded unit's permission
is removed, an upgrade does not recreate it, even if a failed disable left
enable links behind. Use `--enable` explicitly to allow the service again.
Source uninstallation removes the opt-in while retaining desk files unless
`--purge` is given.

Resume requests a reload only for already active desks. On ordinary systemd
installations the sleep hook queues `oscmix-resume.service`, ordered after all
system sleep services so user managers have been thawed before it contacts them.
It neither enables nor starts a user desk. Its journal reports reload failures;
the helper has a 30-second deadline. NixOS uses its native ordered resume action.

The mixer window is the [desktop app](DESKTOP-APP.md), and the installer installs
it last, after the service: the app beside the service's runtime in
`~/.local/lib/oscmix-desk`, its toolkit in `vendor` there, the command
`~/.local/bin/oscmix-desk-app`, the menu entry `oscmix-desk-app.desktop` with
the command's full path, the icon, and the licence texts in
`~/.local/share/licenses/oscmix-desk-app`, where the app's About window names
them. The toolkit is the Slint wheel that `packaging/slint-wheels.json` pins for
the machine (x86-64): the installer downloads it from PyPI once, about 40 MB,
and keeps it in `~/.cache/oscmix-desk`; `--slint-wheel FILE` gives it as a file,
as on a machine without a network. Whatever its origin, a wheel is taken only
with the pinned hash. `--without-app` leaves the app out. Where the app cannot be
installed (no network, another file) everything else is installed, the
installer says so and ends with status 1, and an app of an earlier installation
is taken away rather than left beside the new service, whose modules it would
load. `--without-app` takes such an app away too. A cache of the user's icons
that an earlier release made is made anew; where there is none, none is made.

Releases up to 0.10.2 built the upstream GTK mixer where GTK's development files
were found, and installed it with a launcher (`oscmix-launch`) and a menu entry.
The installer no longer builds it (the backend is built with `GTK=n`), and it
removes what an earlier installation left of it: `oscmix-gtk`, `oscmix-launch`,
the menu entry `oscmix-gtk.desktop` and the mixer's settings schema, with the
installer's backups of them; the icon `oscmix.svg` is the app's now. Nothing
would hand that mixer its backend any more, and an entry left in the menu would
lead nowhere.

## Foreground operation without systemd

```sh
./install.sh --check --manual
./install.sh --manual
~/.local/bin/oscmix-session --dry-run --timeout 0
~/.local/bin/oscmix-session
```

A missing user manager selects manual mode automatically. There is no
automatic startup, hotplug restart or resume reconciliation in this mode.
An existing automatic service must first be deactivated with
`./install.sh --disable` before switching to manual operation. Removing its
opt-in also prevents an existing hotplug rule from starting it. Close manual
sessions before replacing or removing their installed code.

Live use requires access to `/dev/snd/seq` and the interface. For a shared
writer lock, an administrator must create the `audio` group if absent, add
the intended operator to it and arrange this directory at **every boot**:

```sh
sudo install -d -o root -g audio -m 3770 /run/oscmix-desk
```

Start a new login session after changing group membership. On systemd
systems the supplied tmpfiles rule creates the directory. On other init
systems, use the distribution's boot-time directory mechanism. Without this
directory, the per-user fallback does not coordinate different users.
`--no-udev` skips all root integration, including provisioning this lock.

The source installer is tested on Debian 13, Ubuntu 24.04/26.04, Fedora 44/45,
openSUSE Leap 16, Arch and Alpine 3.22 (musl).

## Alpine/OpenRC and Void/runit

Install the ordinary source payload as the intended audio user. The host kernel
must provide ALSA sequencer support (`/dev/snd/seq`); a cloud kernel without the
sound modules cannot operate the interface. Add the user to `audio` and start a
new login session before using it. Build prerequisites are reported by
`./install.sh --check --manual`.

```sh
./install.sh --manual --no-udev
~/.local/bin/oscmix-session --dry-run --timeout 0
sudo python3 scripts/install-service.py install --manager openrc --user YOUR_USER
```

On Void select `--manager runit` instead. The administrator registration takes
the user's home from the account database; `--config /absolute/file.conf` selects
an alternate desk. One registered service is supported per host. Registration
does not enable or start the mixer. Inspect and explicitly activate it with:

```sh
oscmix-service status
sudo oscmix-service enable
~/.local/bin/oscmix-session --status --json
```

The native manager drops to the selected user's UID/groups before loading any
user-installed code. It creates the shared `root:audio` lock directory with mode
`3770` at startup. It retries discovery after a missing/disconnected interface
or a crashed backend with at least five seconds between process starts. A
running desk process does not certify connected or verified hardware.
`start`, `stop`, `reload` and `disable` are explicit administrator operations.
The desktop app connects to the backend of a running session; it neither
starts nor enables a host service. A profile switch signals only the identified
desk process.

Use `sudo oscmix-service reload` when the caller needs a synchronous result.
Reload pins the identified child and waits up to five seconds for its SIGHUP
handler; an unready or replaced child is left unsignalled and the command fails.
OpenRC's `rc-service oscmix-desk reload` uses the same check. Runit's `sv hup`
only queues its control hook; a later refusal is logged with tag `oscmix-desk`
and does not fall back to an unguarded signal.

OpenRC sends output to the host syslog with tag `oscmix-desk`. Runit's `svlogd`
rotates files in `/var/log/oscmix-desk`. If the host already supplies
`/etc/zzz.d/resume` or `/etc/elogind/system-sleep`, registration adds the matching
resume hook. It requests selective reconciliation only for an enabled, running
desk outside maintenance. Install the host's sleep integration first, or update
the adapters under maintenance after adding it. An absent hook directory is
not a claim of automatic resume support.

For an update or software rollback, keep the service fenced while replacing
both the user payload and root-owned adapters from the selected source tree:

```sh
sudo oscmix-service maintenance-begin
./install.sh --manual --no-udev
sudo python3 scripts/install-service.py update
~/.local/bin/oscmix-session --dry-run --timeout 0
sudo oscmix-service maintenance-finish
```

An interrupted update leaves a persistent fence across reboot; repeat the
failed installation/update step before finishing maintenance. The installer
refuses replacement of a registered home without a confirmed stop. Finish
checks configuration and the exact core/bridge build pairing as the audio
user, then restores the previous active/enabled state. Configuration, profiles
and the active marker retain their user ownership and contents. Software
rollback does not roll hardware state back.

To remove host integration, run `sudo oscmix-service disable` followed by
`sudo oscmix-service remove`, then run `./uninstall.sh` as the audio user if the
payload should also be removed. The shared lock directory and user desk are
preserved. These adapters use UID/group isolation; they do not provide the
systemd unit's sandbox.

## NixOS

The [Nix package and module](../packaging/nix/README.md) build the common payload
(service, backend and bridge) and, on x86-64, the desktop app with the Slint
wheel the project pins, in one immutable store output (`withApp = false` leaves
the app out). The option `withGtk` of the releases up to 0.10.2 is gone.
`services.oscmix-desk.enable` installs integration for a selected normal user;
the separate `activate` setting defaults to false. Configuration, profiles and
the marker remain writable user files. The module uses the existing systemd
user service, shared lock rules and persistent package-maintenance fence.

Follow that guide for generation switches, reboot, rollback and removal.

## Fedora Silverblue

Use the [host RPM-layering procedure](SILVERBLUE.md) with the matching Fedora
RPMs. It keeps the common systemd user unit, explicit setup opt-in and
user-owned configuration. The live host's maintenance fence must be managed
explicitly across deployment, reboot and rollback; RPM hooks in the deployment
sandbox cannot own it. The guide includes audio-group provisioning and removal.

## Native packages

Use a package built for your distribution release and architecture: Debian 13
and Ubuntu 24.04/26.04 DEBs, Fedora 44/45 and openSUSE Leap 16 RPMs, and Arch, all
x86_64 (the desktop app's package starts with 0.11.0, Fedora 45 with 0.10.0;
releases before 0.8.0 cover Ubuntu 24.04, Fedora 44, openSUSE Leap 16 and Arch).
A Fedora RPM is not an openSUSE binary, and a newer Ubuntu binary is not
compatible with an older Ubuntu. Verify downloaded packages as described in
[release artifacts](RELEASE-ARTIFACTS.md), or use the
[signed package repositories](PACKAGE-REPOSITORIES.md). Nothing updates itself:
the desktop app says when a newer release is out, and its key `Update now`
installs it on the package repositories and on Arch
([guide](DESKTOP-APP.md#a-newer-version)).

Use the native package manager (`apt install ./...deb`, `dnf install
./...rpm`, `zypper install ./...rpm`, or `pacman -U ./...pkg.tar.zst`). The
package installs files under `/usr`; it does not create your active desk,
enable a service or trigger the device. As the intended audio user:

```sh
oscmix-setup --check
oscmix-setup --init-config
oscmix-session --dry-run --timeout 0
```

`--init-config` refuses to overwrite an existing config. It copies the example, which
routes the computer to the main outputs; the desktop app's Desk files window can create a
`routing.conf` that sets nothing instead. Review the desk,
device permissions and group membership before `oscmix-setup --enable`.
That command creates a per-user opt-in and enables/starts the vendor unit.
`oscmix-setup --disable` removes the opt-in, stops and disables the unit,
and preserves the desk. The opt-in also prevents udev from starting a
disabled-but-never-approved installation.

The package includes its exact backend revision. Installed provenance is
readable at `/usr/share/oscmix-desk/package.json`; the artifact manifest
also hashes the actual packaged files after distribution build processing.

The optional `oscmix-desk-app` package supplies the desktop app, the mixer
window of oscmix-desk's own: the command `oscmix-desk-app`, a desktop entry, the
icon and the Slint toolkit the app was tested with. It depends on the exact core
package version/revision and owns none of the core files. Install the two
matching files with your distribution's package manager; the headless core needs
no library for a window. Removing the app's package leaves the backend,
configuration and activation state in place. Nothing is enabled or started.

The releases up to 0.10.2 had the upstream GTK mixer as the companion package
`oscmix-desk-gtk`. The app's package takes its place and cannot be installed
beside it: both hold the application's icon. Installing the service's and the
app's package in one step with `apt`, `dnf`, `zypper` or `pacman` replaces an
installed companion. For APT, the releases since 0.11.0 bring a transitional
`oscmix-desk-gtk` that needs the app and holds nothing else, so that `apt upgrade`
brings the app by itself; it can be removed afterwards.
[Upgrading](UPGRADING.md#native-packages-the-app-in-the-companions-place)
names the commands.

Use `oscmix-session --status` to inspect installed resources and connection
settings (it names the installed app, its version and its toolkit's), then
`oscmix-desk-app` to open the desktop app against the reviewed desk.
`oscmix-launch`, which opened the upstream GTK mixer, is no longer in the core
package. The [mixer workflow](STATUS.md) explains manual sessions and read-back.

## Migrating an existing source installation

Before installing a native package, stop and disable the old service and
close manual sessions and the upstream mixer. Keep the interface disconnected
through the migration if an old hotplug rule can start the source service.
Installing the new files alone does not remove `.local/bin` programs or
per-user units that override the package.

```sh
systemctl --user disable --now oscmix.service
# For a source installation from 0.9.0 on, use ./install.sh --disable instead.
# Install the selected native package with your package manager.
oscmix-setup --check
oscmix-setup --disable
oscmix-setup --migrate-source
hash -r
oscmix-session --version
```

On Debian, Ubuntu, Fedora and openSUSE the package keeps a copy of the
source installer's system files under `/var/lib/oscmix-desk/legacy-system/`
and installs its own over them. pacman checks for file conflicts
before any package script runs, so on Arch the package refuses to install
over them. A source installation made without `--no-udev` has three; move
them aside before `pacman -U`:

```sh
sudo mkdir -p /var/lib/oscmix-desk/source-system-files
sudo mv /usr/lib/systemd/system-sleep/oscmix \
        /usr/lib/systemd/system/oscmix-resume.service \
        /usr/lib/tmpfiles.d/oscmix-desk.conf \
        /var/lib/oscmix-desk/source-system-files/
sudo systemctl daemon-reload
```

The source udev rule in `/etc/udev/rules.d/` does not conflict; it stays
as a host override that `oscmix-setup --check` reports for review.

Migration prints its backup directory before moving files. Its manifest
records every intended move, so a migration interrupted between moves is
recoverable. Runtime, entry points, old unit and project desktop resources
are preserved there. Config, profiles and active-profile remain in place.
Migration refuses a remaining service opt-in: source permission must not
silently activate the native unit that takes its place.
Custom service drop-ins and `/etc/udev` overrides remain visible for review.
Only known project paths are moved. Cross-filesystem renames are refused;
choose a suitable backup location through `XDG_STATE_HOME` or perform an
explicitly reviewed manual migration.

To return to that source installation, first disable native automatic
operation, then use the exact printed backup path:

```sh
oscmix-setup --disable
oscmix-setup --restore-source /absolute/path/from-the-migration
hash -r
~/.local/bin/oscmix-session --version
```

Restore checks all destination conflicts before moving anything and never
overwrites a new user file. It does not enable the restored unit. Review it
before activation. The source installer refuses to create another shadowing
installation while a native package is present; remove the package first
when deliberately returning to source-only ownership.

## Package upgrades, interrupted transactions and removal

Stop all mixer services and manual/companion processes before changing a
package. Package hooks refuse replacement or removal while a mixer is
running. Do not start manual sessions during the package transaction.
This is coordinated maintenance, not exclusion of arbitrary local writers.

The root-owned marker `/var/lib/oscmix-desk/package-update` of the core package
prevents vendor unit startup while files are being changed. It persists across a
reboot. A successful package configuration/removal clears it; an interrupted
transaction leaves automatic operation blocked until the package is repaired.

The desktop app's package has a marker of its own,
`/var/lib/oscmix-desk/app-package-update`. Close the desktop app before changing
that package; a running service does not keep it from changing, and its marker
does not block the service. The core package is not changed while the desktop
app runs. The desktop app does not start while its own marker or the core
package's stands, and names the marker. Repairing one package never clears the
marker of an incomplete change of the other.

The app's package never gets ahead of its service. Where the core package
refuses a change of both because a mixer is running, an RPM and an Arch
transaction leave both packages as they were. `dpkg -i` goes on to the app's
package and unpacks it; it stays unconfigured, its marker keeps the app from
starting, and installing both packages after the mixer is stopped finishes the
change.
Finish or reinstall the selected package using the package manager before
enabling the service. Do not remove the marker merely to bypass a failure.

A package rollback restores files, not mixer state or audio already played.

## Building a native artifact

Run the build on the target distribution with its packaging tools installed,
as an ordinary build user. Both project and backend inputs are Git revisions;
release builds require a clean project checkout. The build sets the umask 022
itself: the modes inside a package do not depend on the shell it is started
from.

```sh
python3 scripts/build-package.py --format deb \
  --backend-source build/oscmix --output build/packages
```

Use `--format rpm` on the selected RPM distribution and `--format arch` on
Arch. For reproducible Arch `.BUILDINFO`, choose the same unused absolute
`--build-dir` in each clean build environment. The builder creates and removes
only that new scratch directory; an existing directory is refused. It records
the truthful build location instead of rewriting package provenance afterward.
`--package-revision` is the native packaging revision, separate from the
application version. The common staging script never enables host services.
The backend is built without its GTK mixer, and no package holds one.

Add `--with-app --slint-wheel FILE` to build the desktop app's package from the
same pin and build metadata: a separate package, not an alternative core package
with overlapping files. `FILE` is the Slint wheel for the machine as
`packaging/slint-wheels.json` pins it, downloaded beforehand: the build takes it
only with the pinned hash and uses no network. On Debian and Ubuntu the build
host needs `libfontconfig1`, `libfreetype6` and `libstdc++6` installed, from
which `dpkg-shlibdeps` reads what the toolkit's module needs. The installed
manifest is `/usr/share/oscmix-desk/app-package.json`.
