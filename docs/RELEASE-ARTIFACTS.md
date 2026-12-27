# Release artifacts

Each release on GitHub carries:

- `oscmix-desk-<version>.tar.gz`: the source archive with `install.sh`, the
  Python runtime, system integration, tests and documentation. The oscmix
  backend is built from its pinned source during installation.
- `release-manifest.json`: the desk commit, the pinned oscmix commit and the
  archive digest.
- native packages for Debian, Ubuntu, Fedora, openSUSE and Arch, each with
  its build metadata and checksums;
- `slint-<version>-source.tar`: the source of the Slint toolkit that the
  desktop app's packages hold, which the project takes under the GPLv3:
  Slint's source archive from PyPI, every crate of crates.io that the
  wheels' lists of components name, and the source of the code built into
  Slint's binary beyond its crates (Skia at the commit rust-skia builds, with
  Wuffs and the Vulkan Memory Allocator at the revisions Skia's `DEPS` pins),
  each with the hash the project pins, and a `SHA256SUMS` of them inside
  (`scripts/slint-source.py`);
- the hardware and software verification records of the release;
- `SHA256SUMS` over all of these, and `attestation.jsonl`, GitHub's signed
  statement that the release workflow of this repository produced them.

From 0.12.1 on, GitHub locks a release when it is published: its files cannot be changed,
added or taken away any more, and its tag stays on the commit it names.

`oscmix-repositories-<snapshot>.tar.gz`, the signed repository site, is
attached after that workflow and is not listed in `SHA256SUMS`. When the repositories'
metadata is renewed between two releases, the new site is in a pre-release of its own,
`repositories-<snapshot>`, which holds no new version of the program. The
repository publication workflow attests it and attaches that attestation as
`oscmix-repositories-<snapshot>-<run>-<attempt>.attestation.jsonl`; check it
with `gh attestation verify` and `--signer-workflow
relative23/oscmix-desk/.github/workflows/repository-publication.yml`.
Installing from the [package repositories](PACKAGE-REPOSITORIES.md) does not
use it.

From 0.12.1 on, two signatures are attached the same way, made with the key of the package
repositories ([its fingerprint](../packaging/keys/README.md)):
`SHA256SUMS.asc` for all the files above, and `SHA256SUMS-arch.asc` for the Arch packages
alone, without which the desktop app's key `Update now` installs none.

## Check the project's signature

The attestation below says that this repository's workflow on GitHub built a file. The
signature does not depend on GitHub: the key is not kept there. Use the key an installed
desktop app brings from 0.12.1 on, `/usr/lib/oscmix-desk/archive-key.asc`; it came with the
version you already run and not with the download. Without one, take `packaging/keys/oscmix-desk-archive.asc` and compare its fingerprint.

```sh
gpg --import /usr/lib/oscmix-desk/archive-key.asc
gpg --verify SHA256SUMS.asc SHA256SUMS
sha256sum --check --ignore-missing SHA256SUMS
```

`gpg` has to say `Good signature` and the primary key fingerprint
`3C2F 6FF8 D8E2 DFB4 A048  D23E 8755 2FB2 7943 AE1F`, and say nothing of an expired or
revoked key. Its warning that nobody has certified the key only means that you have not
marked it as trusted. Do not install a file that fails here.

## Verify before installing

Download all assets into a new directory and check the attestation, then the
checksums. `gh attestation verify` needs a recent GitHub CLI.

```sh
mkdir oscmix-desk-release && cd oscmix-desk-release
gh release download v0.12.1 --repo relative23/oscmix-desk
gh attestation verify SHA256SUMS \
  --repo relative23/oscmix-desk \
  --signer-workflow relative23/oscmix-desk/.github/workflows/release.yml \
  --source-ref refs/tags/v0.12.1 \
  --deny-self-hosted-runners --bundle attestation.jsonl
sha256sum --check SHA256SUMS
tar -xzf oscmix-desk-0.12.1.tar.gz
cd oscmix-desk-0.12.1
./install.sh
```

Replace `0.12.1` with the release you install. A changed file fails the
checksum check; a checksum without the attestation check proves nothing about
who built the file. See the
[GitHub CLI reference](https://cli.github.com/manual/gh_attestation_verify).

To check a single file, such as the subscription helper package, download it
together with `SHA256SUMS` and `attestation.jsonl`, verify the attestation as
above, then check only that file:

```sh
sha256sum --check --ignore-missing SHA256SUMS
```

## Verification records

The release workflow refuses a tag whose records do not match its files.

| File | Records | Tied to the release by |
| --- | --- | --- |
| `software-qualification.json` (schema 2) | every gate with exit code, duration and log digest (the suite on every supported Python version, coverage, flake, soak, fault repeats, mutation), coverage and mutation counts, the run with the interface switched off | `tested_files_sha256` and `supporting_files_sha256` over the tagged tree, `backend_series_sha256` |
| `hardware-evidence.json` | tone routed through each declared sink and measured at its outputs (`routes`, `sink_channels`, `min_response_db`), the device and its firmware; from 0.10.1 the device is named by `device_pseudonym`, a keyed hash, and a placeholder stands where the serial stood | `desk_source.runtime_sha256`, `running_backend` (running binary digest, upstream commit, patch series digest) |
| `loopback-route-evidence.json` (schema 2; required from 0.10.2, 0.9.0 attached schema 1) | each declared playback route shown through output loopback: a left and a right tone on the route's capture channels, 30 dB apart, each output's loopback flag measured before and after, the same routes as the hardware evidence; the device named by `device_pseudonym` | as the hardware evidence |
| `write-sweep-ucx2.json` (schema 3) | each writable register written and read back, one backend operation per chunk (`transactions`), a verdict per register (`findings`), restoration | as the hardware evidence |
| `lifecycle.json` (schema 2) | installation, physical disconnect and reconnect of the interface, status output and restoration of the host | `installed_runtime_sha256` |

These are measurements of one host and one UCX II; they are not a guarantee
for another setup.

## Reproduce the source archive

```sh
python3 scripts/build-release.py --ref v0.12.1 --output build/first
python3 scripts/build-release.py --ref v0.12.1 --output build/second
diff -r build/first build/second
```

The builder reads Git objects, so uncommitted changes do not enter the
archive, and gzip carries no file name or timestamp. This covers the source
archive, not the separately compiled C backend. The attestation cannot
authenticate upstream oscmix's unsigned history; the pinned commit stands in
for that (see the [security model](SECURITY-MODEL.md)).
