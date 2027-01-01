class Splat < Formula
  desc "Memory-efficient port of the Flameshot screenshot tool"
  homepage "https://github.com/jkumz/splat"
  url "https://github.com/jkumz/splat/releases/download/v0.1.0/splat-macos-arm64.tar.gz"
  sha256 "17d25decc839f6328309c3896674ae04733889ed607cbb0c5bcc0ba8ae812b84"
  license "GPL-3.0-or-later"

  depends_on arch: :arm64
  depends_on macos: :sequoia

  def install
    libexec.install "splat", "install.sh", "open.sh", "uninstall.sh", "Info.plist", "icons", "LICENSE",
                    "licences"
    bin.write_exec_script libexec/"splat"
    (bin/"splat-install").write_env_script libexec/"install.sh", {}
    (bin/"splat-uninstall").write_env_script libexec/"uninstall.sh", {}
  end

  def caveats
    <<~EOS
      To make ~/Applications/Splat.app and start it now and at every login, run:
        splat-install
      Run it again after every upgrade. Before you uninstall Splat, run:
        splat-uninstall
    EOS
  end

  test do
    assert_match "usage: splat", shell_output("#{bin}/splat --help")
  end
end
