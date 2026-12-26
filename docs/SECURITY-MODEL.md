# Security model

## Local control and cooperating writers

Desk and its mixer window, the desktop app, talk to the backend over one Unix
packet socket per interface, selected by USB id and device serial. There is
no UDP fallback, and no UDP listener unless `[remote]` in routing.conf turns
one on (below). The socket is `0660` inside the shared
`3770 root:audio` runtime directory `/run/oscmix-desk`. File permissions
decide who may connect; kernel peer credentials and the backend, ALSA bridge
and device association identify the connection.

A desk operation holds the backend's operation lease from its first write to
its last read-back; a mixer window's edits wait for it. The desk also holds a device file
lock for configuration and profile-marker changes. A slow consumer, expired
lease, malformed delivery or disconnected backend cannot authorize later
writes, and nothing is replayed after a reconnect.

This coordinates cooperating local users; it does not isolate them. Any
account with access to the socket can write its own client. Root and accounts
with raw MIDI/USB access can bypass the clients. Physical controls are outside
the lease. Such access can change faders, routing and **phantom power**: the
desk reads `48v` but cannot set it, while the desktop app (it asks first) and
the protocol can.

Upstream's standalone UDP mode is not used. It listens on `127.0.0.1:7222`
without authenticating the sender; the desk refuses to work with it.

## The OSC remote control

`[remote]` in routing.conf opens a UDP port in the service
([guide](OSC-REMOTE.md)). It is off by default, and a profile cannot turn it
on. Turned on without further settings it listens on `127.0.0.1` and takes
commands from this machine alone, which means from every local account.
Listening at another address requires the clients to be named.

UDP has no login. The service compares a packet's source address with the
named clients and drops the rest, which keeps out a mistake, not an attacker
on the same network who forges the address. What such a packet can do is
limited: its address must be in the interface's register table and its value
in that register's range, or it is refused before it reaches the backend.
Phantom power needs `phantom = true`; the clock, the hardware options and
deleting a recording are out of reach. The connection to the backend has the
desktop app's role, holds no lease and cannot write during a desk operation.
The log takes at most 200 lines of refusals until the port is opened anew.

## The question for a newer release

The desktop app asks `https://github.com/relative23/oscmix-desk/releases/latest`
at its start and then once a day where that leads; the service never does.
GitHub sees the computer's address and the program's name, `oscmix-desk-app`:
no version, no cookie, nothing of the interface or the desk. The certificate is
checked, and the answer is not followed. All the app takes from it is three
numbers, and only from an address of this project's own releases; every word,
link and command the window shows is the app's. `[app] updates = off` in
routing.conf or the switch in the Preferences turns the daily question off
([guide](DESKTOP-APP.md#a-newer-version)).

## Installing a newer release

Only a press of `Update now` installs one, and only after an administrator's
password in the system's own dialog; polkit asks each time and keeps no answer
(`io.github.relative23.oscmix-desk.update`). What then runs as root is one
program of the app's package, `/usr/lib/oscmix-desk/app-update`. It trusts the
app with nothing but the wish for a version:

- The version must be three numbers and newer than the installed one, so the
  program cannot be used to go back to an older release.
- On the project's package repositories `apt`, `dnf` or `zypper` does the work
  with the checks it always makes: the signed index and the packages' hashes or
  signatures ([how](PACKAGE-REPOSITORIES.md)). Only the service's and the app's
  package are named, and `apt` may remove none.
- On Arch the app downloads `SHA256SUMS-arch`, its signature and the two
  packages from the release's page. The program copies them into a folder only
  root can enter and checks the copies: the project's repository key must have
  signed the list, with a subkey that is neither expired nor revoked, and each
  package must have the hash the list gives it. The key is the one in the
  installed package. A file that was exchanged on GitHub is refused, and the
  commands the window shows for a terminal go through the same program and the
  same check.
- A system that is not subscribed to the project's repository gets no key.

The packages' own guard still refuses a change while a mixer runs. The app is
ended by its process handle, not by a number another process could have taken
over, and it starts again whatever came of the change. The service has no part
in any of this.

### If GitHub or the download is in the wrong hands

The releases, their pages and the package repositories are all served by GitHub.
The key that signs them is not there: signing is done on the maintainer's own
computer, and no workflow has the key. Somebody who takes over the GitHub account
or sends a download elsewhere

- cannot have a package installed by `Update now`: it would lack the project's
  signature, and the key it is checked against came with the version already
  installed;
- cannot have an older version installed, even one the project signed;
- can hold a new version back, or name one that does not exist. The app then says
  nothing, or the update ends without a change;
- can change the pages and guides a browser opens. Take no key and no command from
  there: [check files you download yourself](RELEASE-ARTIFACTS.md#check-the-projects-signature)
  against the key an installed app brings.

What the check cannot notice is a package the project itself signed: a stolen
signing key, or a build that was tampered with before it was signed.

## What the service is allowed to do

`systemd/oscmix.service` runs as the user, sandboxed as far as a user
manager allows: `NoNewPrivileges`, `ProtectSystem=strict`,
`ProtectHome=read-only`, `PrivateTmp`, `LockPersonality`,
`MemoryDenyWriteExecute`, `SystemCallArchitectures=native`,
`SystemCallFilter=@system-service`, `RestrictAddressFamilies` limited to UNIX
and IP sockets, `UMask=0077`, `KeyringMode=private`, `RestrictNamespaces`,
`RestrictSUIDSGID`, `RestrictRealtime`, `ProtectKernelTunables` and
`ProtectControlGroups`. `tests/test_unit_file.py` holds the unit to this
list; capability and cgroup directives are left out because a user manager
refuses to start a unit with them.

Declared is not always applied. With
`kernel.apparmor_restrict_unprivileged_userns=1` (the Ubuntu default since
24.04) the user manager silently drops `ProtectSystem`, `ProtectHome` and
`PrivateTmp`; `NoNewPrivileges`, the seccomp filter,
`MemoryDenyWriteExecute`, `RestrictAddressFamilies` and `LockPersonality`
still apply. Check a machine with:

```sh
pid=$(systemctl --user show -p MainPID --value oscmix.service)
grep ' / / ' /proc/$pid/mountinfo      # "ro," means the mount sandbox applies
grep -E 'NoNewPrivs|Seccomp:' /proc/$pid/status
```

NixOS and Silverblue use the same user unit. OpenRC and runit run the session
as the explicitly registered ordinary user without a systemd sandbox.

The systemd resume hook is a short root operation: it queues a fixed system
unit that asks the user managers to reload already active desks after the
sleep services finish. It does not read routing configuration, does not start
an inactive desk and is stopped after 30 seconds.

## What the session writes

The session creates its device lock, and the backend its control socket and
owner lock, in `/run/oscmix-desk/`. Without root integration the runtime
directory falls back to `$XDG_RUNTIME_DIR/oscmix-desk/`, then to the
configuration directory, with a narrower coordination scope. A permission
failure on the selected directory is a refusal, never a reason to pick a
different one. `ReadWritePaths` names only the shared runtime directory.
Beside the device lock, every writer stores its write journal
(`<interface>.written.<uid>.json`, mode 0660, one per user because the sticky
directory lets nobody replace another user's file): what it sent and the
backend acknowledged, replaced atomically while the lock is held. The desktop
app and the OSC remote control hold no lock and each store a file of their own
there (`<interface>.app.<uid>.json`, `<interface>.remote.<uid>.json`), with
what the interface never reports. Only the shared or runtime directory holds
one, never the configuration directory. With `[desk] enforce = watch` the
service keeps one more connection to its own backend: a reader, checked like
every connection, that holds no lease and sends no write; the reconciles it
asks for take the lock and lease like any other.

The routing configuration is read-only to the service. The CLI and the desktop
app, outside the service, write the profile marker and a captured profile: a
temporary file takes the name once it is complete, and a captured profile
never replaces a file. `--dump-config` prints to standard output. The app also
writes `routing.conf` and the profiles, only when a hand saves them there, in
one rename, and refuses where the file changed in the meantime. What the app
keeps for itself is in [its guide](DESKTOP-APP.md#what-the-app-keeps).

## Who can reach the lock

`/run/oscmix-desk` belongs to `root:audio` with mode 3770. Members of `audio`
can hold a lock there; nobody else can. A member can still hold a lock
indefinitely or plant a file at another member's lock path -- the latter is
refused with its reason, the former is a wait. That is the trust the group
grants, and it is the group that may drive the interface at all. The same
member can write a journal of their own that a reader merges; each is read
with `O_NOFOLLOW`, bounded and schema-checked, and `--dump-config --include-written` labels what it
renders as unconfirmed -- a member who can drive the interface gains nothing
by falsifying a record of it. The PIN and
REMEMBER policy decides whether a later desk operation overwrites a manual
change; it never saves that change into the configuration.

## Signalling other processes

The session may terminate a leftover `oscmix` backend of the same user for
the same device endpoint when no supervising session is alive. It opens a
pidfd, checks the endpoint owner, the backend/bridge identity and the missing
supervisor again, and signals through that handle. A process it cannot verify
is reported, never signalled, and it never falls back to a bare PID.

## Supply chain

`install.sh` builds the pinned upstream commit with the versioned patch series
in `patches/backend-series.json`, verifying every patch hash and recording the
resulting build identity. `OSCMIX_REF` must equal the pinned SHA; `--no-build`
verifies the installed series. Upstream publishes no signed tags, so the pinned
revision and patch hashes identify the inputs but do not prove them correct.

Releases carry checksums and a GitHub build attestation
([verification](RELEASE-ARTIFACTS.md)). The package repositories are signed
with the project key ([key](../packaging/keys/README.md)); private keys never
enter the repository, CI or the published site.

## Not in scope

Isolation from other authorized hardware users, remote access beyond the OSC
remote control above, and the audio data itself. This project configures a mixer; it does not carry audio.
