{
  description = "Memory-efficient port of the Flameshot screenshot tool";

  inputs.nixpkgs.url = "https://channels.nixos.org/nixpkgs-unstable/nixexprs.tar.xz";

  outputs = { self, nixpkgs }:
    let
      version = "0.1.0"; # release
      builds = {
        aarch64-darwin = {
          name = "splat-macos-arm64";
          sha256 = "c7cedf995de63918c43c7a714cab1a86d19c4f6119900ba378be0620803c5c1c"; # macos
        };
        x86_64-linux = {
          name = "splat-linux-x86_64";
          sha256 = "6516742020f0757007d91cf05e1ddb5818f0b6648a43399afc26b644f7203e7e"; # linux
        };
      };
      package = system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          build = builds.${system};
          mac = system == "aarch64-darwin";
        in
        pkgs.stdenvNoCC.mkDerivation {
          pname = "splat";
          inherit version;
          src = pkgs.fetchurl {
            url = "https://github.com/jkumz/splat/releases/download/v${version}/${build.name}.tar.gz";
            inherit (build) sha256;
          };
          nativeBuildInputs = [ pkgs.makeWrapper ]
            ++ pkgs.lib.optional (!mac) pkgs.autoPatchelfHook;
          buildInputs = pkgs.lib.optional (!mac) pkgs.stdenv.cc.cc.lib;
          dontBuild = true;
          # Changing the Mac program would break its signature.
          dontStrip = true;
          dontFixup = mac;
          installPhase = ''
            runHook preInstall
            mkdir -p $out/bin $out/share/licenses/splat
            cp -R LICENSE licences $out/share/licenses/splat/
          '' + (if mac then ''
            mkdir -p $out/libexec
            cp -R splat install.sh open.sh uninstall.sh Info.plist icons LICENSE licences $out/libexec/
            makeWrapper $out/libexec/splat $out/bin/splat
            makeWrapper $out/libexec/install.sh $out/bin/splat-install
            makeWrapper $out/libexec/uninstall.sh $out/bin/splat-uninstall
          '' else ''
            install -Dm755 splat $out/libexec/splat
            install -Dm644 splat.desktop -t $out/share/applications
            install -Dm644 splat.svg -t $out/share/icons/hicolor/scalable/apps
            makeWrapper $out/libexec/splat $out/bin/splat \
              --set-default SPLAT_HARFBUZZ ${pkgs.lib.getLib pkgs.harfbuzz}/lib/libharfbuzz.so.0
          '') + ''
            runHook postInstall
          '';
          meta = {
            description = "Memory-efficient port of the Flameshot screenshot tool";
            homepage = "https://github.com/jkumz/splat";
            license = pkgs.lib.licenses.gpl3Plus;
            platforms = builtins.attrNames builds;
            sourceProvenance = [ pkgs.lib.sourceTypes.binaryNativeCode ];
            mainProgram = if mac then "splat-install" else "splat";
          };
        };
    in
    {
      packages = builtins.mapAttrs (system: _: { default = package system; }) builds;
    };
}
