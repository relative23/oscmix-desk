{
  lib,
  stdenv,
  fetchgit,
  git,
  python3,
  pkg-config,
  alsa-lib,
  makeWrapper,
  coreutils,
}:
let
  project = ../..;
  series = builtins.fromJSON (builtins.readFile ../../patches/backend-series.json);
  version = builtins.head (
    builtins.match ".*__version__ = \"([0-9.]+)\".*" (
      builtins.readFile ../../src/oscmix_desk/constants.py
    )
  );
  # The hash below is the hash of this revision's export. A series that moves
  # to another revision brings its own; tests/test_nix_package.py holds the
  # two together, so that the move is noticed without Nix.
  revision = "89ed835ecf8118a21d1d451be7d71944fa5ec384";
  upstream =
    assert lib.assertMsg (series.upstream == revision)
      "package.nix holds the hash of ${revision}, the series names ${series.upstream}";
    fetchgit {
      url = "https://github.com/michaelforney/oscmix.git";
      rev = revision;
      # Keep the commit object for the common git-archive preparation path.
      leaveDotGit = true;
      fetchSubmodules = false;
      hash = "sha256-PfyZ1C/Z5tESK142DEJXjrmsXz06LEMI93KXqlxb1ek=";
    };
in
stdenv.mkDerivation {
  pname = "oscmix-desk";
  inherit version;
  src = lib.fileset.toSource {
    root = project;
    fileset = lib.fileset.unions (
      [
        ../../bin/oscmix-session
        (lib.fileset.fileFilter (file: file.hasExt "py") ../../src)
        ../../scripts/prepare-backend.py
        ../../scripts/install-payload.sh
        ../../patches/backend-series.json
        ../../config/routing.conf.example
        ../../systemd/oscmix.service
        ../../packaging/package-guard
        ../../LICENSE
        ../../COPYRIGHT
        ../../patches/LICENSE
      ]
      ++ map (patch: ../../patches + "/${patch.file}") series.patches
    );
  };

  nativeBuildInputs = [
    git
    python3
    pkg-config
    makeWrapper
  ];
  buildInputs = [ alsa-lib ];
  dontConfigure = true;
  strictDeps = true;
  # Install checks execute Python before Nix makes the output read-only.
  # Timestamp-based .pyc files would otherwise make repeated builds differ.
  env.PYTHONDONTWRITEBYTECODE = "1";

  buildPhase = ''
    runHook preBuild
    # The fixed-output store is owned by root, not this sandbox builder.
    # Trust only this hash-checked repository for the two git reads below.
    export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0=${upstream}
    python3 scripts/prepare-backend.py --upstream ${upstream} --destination backend
    make -C backend -j"$NIX_BUILD_CORES" oscmix alsaseqio
    runHook postBuild
  '';

  installPhase = ''
    runHook preInstall
    install_file() { install -D -m "$1" "$2" "$3"; }
    source scripts/install-payload.sh
    payload_runtime "$PWD" "$out/lib/oscmix-desk/oscmix_desk"
    payload_entry_points "$PWD" "$out/bin"
    payload_backend "$PWD/backend" "$out/bin" "$out/share"
    install_file 644 config/routing.conf.example "$out/share/oscmix-desk/routing.conf.example"
    install_file 644 LICENSE "$out/share/licenses/oscmix-desk/LICENSE"
    install_file 644 COPYRIGHT "$out/share/licenses/oscmix-desk/COPYRIGHT"
    install_file 644 backend/LICENSE "$out/share/licenses/oscmix-desk/oscmix-LICENSE"
    install_file 644 patches/LICENSE "$out/share/licenses/oscmix-desk/oscmix-patches-LICENSE"
    install_file 755 packaging/package-guard "$out/bin/oscmix-package-guard"
    substituteInPlace "$out/bin/oscmix-session" \
      --replace-fail '#!/usr/bin/env python3' '#!${python3}/bin/python3'
    substituteInPlace "$out/bin/oscmix-package-guard" \
      --replace-fail '#!/usr/bin/python3 -I' '#!${python3}/bin/python3 -I'
    install_file 644 systemd/oscmix.service "$out/lib/systemd/user/oscmix.service"
    substituteInPlace "$out/lib/systemd/user/oscmix.service" \
      --replace-fail 'ExecStart=%h/.local/bin/oscmix-session' "ExecStart=$out/bin/oscmix-session" \
      --replace-fail 'ExecReload=/bin/kill' 'ExecReload=${coreutils}/bin/kill'
    runHook postInstall
  '';

  # The wrapper keeps the executable's basename. /proc identity checks and
  # package maintenance must still recognize the real process after exec.
  postFixup = ''
    mkdir -p "$out/libexec"
    mv "$out/bin/oscmix-session" "$out/libexec/oscmix-session"
    makeWrapper "$out/libexec/oscmix-session" "$out/bin/oscmix-session" \
      --set-default OSCMIX_BIN_BACKEND "$out/bin/oscmix" \
      --set-default OSCMIX_BIN_ALSASEQIO "$out/bin/alsaseqio"
  '';

  doInstallCheck = true;
  installCheckPhase = ''
    runHook preInstallCheck
    python3 scripts/prepare-backend.py --verify "$out/bin/oscmix" "$out/bin/alsaseqio"
    test "$("$out/bin/oscmix-session" --version)" = "${version}"
    runHook postInstallCheck
  '';

  passthru = {
    inherit upstream;
    backendSeries = series;
  };
  meta = {
    description = "Declarative Fireface mixer state with its coordinated oscmix backend";
    homepage = "https://github.com/relative23/oscmix-desk";
    license = [
      lib.licenses.gpl3Plus
      lib.licenses.isc
      lib.licenses.unlicense # upstream intpack.h
    ];
    platforms = lib.platforms.linux;
    mainProgram = "oscmix-session";
  };
}
