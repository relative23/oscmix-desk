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
  fetchurl,
  autoPatchelfHook,
  fontconfig,
  freetype,
  libxkbcommon,
  wayland,
  libGL,
  # Package sets from 26.05 on name the X libraries at the top level; an
  # older one has them only in its xorg set.
  xorg,
  libx11 ? xorg.libX11,
  libxcursor ? xorg.libXcursor,
  libxi ? xorg.libXi,
  libxrender ? xorg.libXrender,
  # The desktop app with the Slint wheel the project pins, for x86-64 only.
  withApp ? stdenv.hostPlatform.system == "x86_64-linux",
}:
let
  project = ../..;
  series = builtins.fromJSON (builtins.readFile ../../patches/backend-series.json);
  # No package set holds Slint's Python API: the app takes the published wheel
  # its pins name, by their hash, as the other packages of the app do.
  slint = builtins.fromJSON (builtins.readFile ../../packaging/slint-wheels.json);
  pinned = slint.wheels.${stdenv.hostPlatform.parsed.cpu.name};
  wheel = fetchurl {
    url = pinned.url;
    name = pinned.file;
    sha256 = pinned.sha256;
  };
  # What the toolkit opens by name for a window: the libraries the app's
  # other packages ask for.
  windowLibraries = [
    libxkbcommon
    wayland
    libx11
    libxcursor
    libxi
    libxrender
    libGL
  ];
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
      ++ lib.optionals withApp [
        ../../bin/oscmix-desk-app
        (lib.fileset.fileFilter (
          file:
          lib.any file.hasExt [
            "py"
            "slint"
            "svg"
            "ttf"
            "json"
            "txt"
          ]
        ) ../../src/oscmix_desk_app)
        ../../scripts/stage-app.py
        ../../packaging/slint-wheels.json
        ../../packaging/slint-components.json
        ../../packaging/slint-notices.txt
        ../../desktop/oscmix-desk-app.desktop
        ../../desktop/oscmix.svg
      ]
    );
  };

  nativeBuildInputs = [
    git
    python3
    pkg-config
    makeWrapper
  ]
  ++ lib.optional withApp autoPatchelfHook;
  buildInputs = [
    alsa-lib
  ]
  ++ lib.optionals withApp [
    stdenv.cc.cc.lib
    fontconfig
    freetype
  ];
  # Only the toolkit is patched (postFixup), so the backend's binaries stay
  # as they were built and checked.
  dontAutoPatchelf = true;
  # The toolkit's files stay as the wheel holds them.
  stripExclude = [ "lib/oscmix-desk/vendor/*" ];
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
  ''
  + lib.optionalString withApp ''
    # The app's package payload, as the other packages of the app take it.
    python3 scripts/stage-app.py --destdir "$TMPDIR/app" --slint-wheel ${wheel}
    cp -r "$TMPDIR/app/usr/lib/oscmix-desk/oscmix_desk_app" \
      "$TMPDIR/app/usr/lib/oscmix-desk/vendor" "$out/lib/oscmix-desk/"
    install_file 755 "$TMPDIR/app/usr/bin/oscmix-desk-app" "$out/bin/oscmix-desk-app"
    substituteInPlace "$out/bin/oscmix-desk-app" \
      --replace-fail '#!/usr/bin/env python3' '#!${python3}/bin/python3'
    install_file 644 "$TMPDIR/app/usr/share/applications/oscmix-desk-app.desktop" \
      "$out/share/applications/oscmix-desk-app.desktop"
    substituteInPlace "$out/share/applications/oscmix-desk-app.desktop" \
      --replace-fail 'Exec=oscmix-desk-app' "Exec=$out/bin/oscmix-desk-app"
    install_file 644 "$TMPDIR/app/usr/share/icons/hicolor/scalable/apps/oscmix.svg" \
      "$out/share/icons/hicolor/scalable/apps/oscmix.svg"
    cp -r "$TMPDIR/app/usr/share/licenses/oscmix-desk-app" "$out/share/licenses/"
  ''
  + ''
    runHook postInstall
  '';

  # The wrapper keeps the executable's basename. /proc identity checks and
  # package maintenance must still recognize the real process after exec.
  # The app runs as the interpreter with its command as an argument, and the
  # package guard knows it by that argument, so it gets no wrapper.
  postFixup = ''
    mkdir -p "$out/libexec"
    mv "$out/bin/oscmix-session" "$out/libexec/oscmix-session"
    makeWrapper "$out/libexec/oscmix-session" "$out/bin/oscmix-session" \
      --set-default OSCMIX_BIN_BACKEND "$out/bin/oscmix" \
      --set-default OSCMIX_BIN_ALSASEQIO "$out/bin/alsaseqio" \
      ${lib.optionalString withApp ''--set-default OSCMIX_BIN_APP "$out/bin/oscmix-desk-app"''}
  ''
  + lib.optionalString withApp ''
    autoPatchelf "$out/lib/oscmix-desk/vendor"
    # The toolkit's library opens these itself; its search path names them.
    patchelf --add-rpath "${lib.makeLibraryPath windowLibraries}" \
      "$out/lib/oscmix-desk/vendor/slint/slint.abi3.so"
  '';

  doInstallCheck = true;
  installCheckPhase = ''
    runHook preInstallCheck
    python3 scripts/prepare-backend.py --verify "$out/bin/oscmix" "$out/bin/alsaseqio"
    test "$("$out/bin/oscmix-session" --version)" = "${version}"
  ''
  + lib.optionalString withApp ''
    # The app finds itself, the service's modules and its toolkit; loading
    # the toolkit opens a window, which a build cannot.
    test "$("$out/bin/oscmix-desk-app" --version)" = "$(printf 'oscmix-desk-app %s\nSlint %s' ${version} ${slint.version})"
  ''
  + ''
    runHook postInstallCheck
  '';

  passthru = {
    inherit upstream;
    backendSeries = series;
  }
  // lib.optionalAttrs withApp { slintWheel = wheel; };
  meta = {
    description = "Declarative Fireface mixer state with its coordinated oscmix backend";
    homepage = "https://github.com/relative23/oscmix-desk";
    license = [
      lib.licenses.gpl3Plus
      lib.licenses.isc
      lib.licenses.unlicense # upstream intpack.h
    ]
    # Slint is taken under the GPLv3, the font is Archivo's; the licences of
    # Slint's components are in share/licenses/oscmix-desk-app/Slint-NOTICES.txt.
    ++ lib.optionals withApp [
      lib.licenses.gpl3Only
      lib.licenses.ofl
    ];
    platforms = lib.platforms.linux;
    mainProgram = "oscmix-session";
  };
}
