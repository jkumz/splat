class Splat < Formula
  desc "Memory-efficient port of the Flameshot screenshot tool"
  homepage "https://github.com/jkumz/splat"
  url "https://github.com/jkumz/splat/releases/download/v0.1.0/splat-macos-arm64.tar.gz"
  sha256 "19e371fdef7ffc50e8fa0f726cb73fddebf2dea1980b969dddc1859a673232d9"
  license "GPL-3.0-or-later"

  depends_on arch: :arm64
  depends_on macos: :sequoia

  def install
    libexec.install "splat", "install.sh", "uninstall.sh"
    prefix.install "licences"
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
