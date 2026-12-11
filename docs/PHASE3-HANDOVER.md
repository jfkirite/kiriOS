# Phase 3 → Phase 4/5 hand-over notes

Collected from the Phase 3 package writers/reviewers (2026-12-08). Each item is something the ISO,
installer or a VM/hardware test must do or confirm because of a Phase 3 package.

## kiri-printing

### Phase 4 / installer must

- Integrator: create docs/HARDWARE-TESTED.md with the brand/driver table: driverless IPP/ipp-usb first; HP hplip; Samsung splix; Brother brlaser; Epson escpr; Gutenprint/foomatic for others. Mark as EULA-only and not shipped: escpr2, hplip-plugin, Canon cnijfilter2/cnrdrvcups-lb, kyocera-cups, epsonscan2. The PKGBUILD comment points there.
- Integrator: in docs/USER-GUIDE.md, say that 'Print to PDF' comes from the Qt/KDE and LibreOffice print dialogs (Export as PDF). cups-pdf creates no queue by itself, and its output would go to /var/spool/cups-pdf/<user>.
- ISO: if a visible 'PDF printer' queue is wanted, create it in the Phase 4 ISO/airootfs or Calamares customization (with its Out directory set to ~/Documents or similar), not from kiri-printing.
- ISO: put kiri-printing and its [kiri] driver deps (splix, brlaser, epson-inkjet-printer-escpr) in the package list and offline repo. Leave cups-browsed disabled. Check that the live session also has cups and avahi running, since presets only apply on install, so the live airootfs may need the same units enabled.
- Calamares: the user needs no extra printer/scanner groups beyond the normal wheel setup.
- Phase 7: the welcome app needs a guided flow for vendor-EULA drivers, including the HP plugin for LaserJet MFPs (user accepts HP's licence; download and install with no terminal). Until then, recommend driverless/ipp-usb setup for those models.
- Phase 6: if pacredir is adopted, re-check how nss-mdns and resolved MulticastDNS work together. kiri-printing deliberately ships no resolved drop-in.

### Still to verify (VM or real hardware)

- The package has not been built (makechrootpkg is the integrator's job). It depends on splix, brlaser and epson-inkjet-printer-escpr from pkgs/aur being built into [kiri] first.
- 'systemctl preset' inside a pacstrap/Calamares chroot is not exercised on a real target. Needs a VM check that cups and avahi-daemon are enabled after install and that cups-browsed and ipp-usb.service are not.
- In a VM: that *.local printer names resolve via nss-mdns alongside systemd-resolved (if enabled), and that there is no conflict with pacredir mDNS.
- Real hardware: USB printer through ipp-usb plus print-manager auto-add; HP device notification from hplip's udev rule (hp-config_usb_printer) on a live desktop; Brother, Epson and Samsung drivers with real printers; scanning with sane-airscan and Skanpage.
- That a non-root wheel user can add a printer in Settings > Printers via the cups-pk-helper polkit prompt without joining any extra group.

## kiri-pacific-defaults

### Phase 4 / installer must

- The installer (Calamares) must copy /usr/share/kiri/arch-mirrorlist-pacific to the target's /etc/pacman.d/mirrorlist. This package deliberately does not do that, because pacman-mirrorlist owns that file.
- The keyboard is not set by this package. Calamares/locale1 must set the US layout plus NZ Maori (nz variant mao) as a second layout, switchable from the panel.
- ParallelDownloads=3 is not set by this package. It belongs in the Phase 4 pacman.conf template for the ISO and the target.
- LANG (en_NZ.UTF-8) and the timezone (Pacific/Rarotonga) must be preselected in Calamares. This package only makes sure the en_NZ, mi_NZ and en_US locales exist in locale.gen.
- kiri-pacific-defaults (or kiri-meta) must be in the live ISO package list. Its post_install then runs in the target when the system is installed with pacstrap/pacman. If Calamares unpackfs copies the live system instead, the live image's locale.gen and papersize edits are already applied, and the preset also needs to be applied in the target (enable timesyncd and paccache.timer, for example through Calamares' services module or a systemctl preset-all step).

### Still to verify (VM or real hardware)

- Full pacman install and removal in a clean chroot or VM: a real locale-gen run, real systemctl preset, and systemd's pacman hook reloading the paccache drop-in. The integrator's build and VM test should cover this.
- That paccache.timer then runs with -k2 on a booted system (systemctl cat paccache.service, then trigger it).
- That the mirrors in the static list can be reached from the Cook Islands. The mirror order follows archlinux.org's score, not latency measured from Rarotonga.

## kiri-desktop-defaults

### Phase 4 / installer must

- pacman.conf for the ISO build AND the installed target needs: NoExtract = usr/lib/qt6/plugins/discover/packagekit-backend.so usr/lib/qt6/plugins/discover/kns-backend.so usr/lib/qt6/plugins/discover-notifier/DiscoverPackageKitNotifier.so etc/xdg/autostart/org.kde.discover.notifier.desktop. Before committing, check these exact paths against 'pacman -Fl discover' for the discover version being built. Discover then shows Flatpak only and the stock notifier never autostarts, which kiri-update replaces.
- Live ISO caveat: offline installs copy the live image (unpackfs), so this package's permissive files are present in the live system too. The live session must NOT automount internal disks and must not mount them without a password. Ship two live-only overrides. (a) /home/<liveuser>/.config/kded_device_automounterrc (or /etc/skel only for the live user) with [General] AutomountEnabled=true, AutomountOnLogin=false, AutomountUnknownDevices=false, AutomountOnPlugin=true: USB sticks still work, internal disks are not touched. (b) /etc/polkit-1/rules.d/49-kiri-live-udisks.rules: if action.id is org.freedesktop.udisks2.filesystem-mount-system, return polkit.Result.AUTH_ADMIN (admin password prompt); otherwise return polkit.Result.NOT_HANDLED. Lower number wins, and /etc rules sort before /usr/share rules with the same name.
- If the live polkit rule goes into archiso airootfs: extra/polkit 128 ships /etc/polkit-1/rules.d as 0750 root:102 (polkitd). profiledef.sh needs file_permissions['/etc/polkit-1/rules.d']='0:102:750' and file_permissions['/etc/polkit-1/rules.d/49-kiri-live-udisks.rules']='0:0:644'. Otherwise pacman warns about permission mismatches and the live image differs from what polkit expects. Better: put both live overrides in a live-only package or a Calamares-removed path.
- Calamares must remove the live overrides from the target. Use a shellprocess job after unpackfs (dontChroot: false): 'rm -f /etc/polkit-1/rules.d/49-kiri-live-udisks.rules' and remove the live user's home (Calamares' removeuser module deletes the live user and home), or 'pacman -Rns --noconfirm kiri-live-overrides' if packaged. Then the installed system gets the full automount and polkit defaults from kiri-desktop-defaults.
- The firewalld zone references 'wsdd-discovery', which extra/wsdd provides (a dependency). Keep wsdd in the ISO package list or the zone will not load.
- When pacstrapping or installing kiri-desktop-defaults in the ISO build, post_install sets firewalld's DefaultZone to kiri and Flathub's subset to verified in the image; unpackfs carries both to the target. Do not re-run post_install in Calamares. Verify /etc/firewalld/firewalld.conf has DefaultZone=kiri in the built image.
- Flathub: the flathub remote comes from flatpak's /usr/share/flatpak/remotes.d. If the image build creates /var/lib/flatpak before kiri-desktop-defaults' post_install runs, the subset is applied then. Otherwise check the image's /var/lib/flatpak/repo/config for xa.subset=verified, and if missing run 'flatpak remote-modify --system --subset=verified flathub' in customize_airootfs. The Phase 7 welcome app's 'Show all Flathub apps' (admin) switch runs 'flatpak remote-modify --system --subset= flathub' via pkexec.
- KDE Connect is installed but its ports are not open in the kiri zone (pending owner decision). If the owner wants it on by default, add <service name="kdeconnect"/> to kiri.xml; otherwise the welcome app needs a 'Connect my phone' toggle that adds it via firewalld D-Bus/pkexec.

### Still to verify (VM or real hardware)

- Automount at login and on plug for USB sticks, SD cards, Android MTP, iPhone (usbmuxd) and internal second disks in a real Plasma 6.8 session. kded_device_automounterrc key names come from research; they still need a VM test with real devices.
- The polkit rule letting a logged-in user mount an internal partition without a password (needs a VM with a second disk), and that SSH or other-seat sessions still get prompted.
- Discover honours /etc/xdg/PlasmaDiscoverUpdates and offers no unattended-update toggle; Discover shows only verified Flathub apps once the subset is set.
- Flatpak apps (e.g. LibreOffice or OnlyOffice from Flathub) can open files on /run/media/<user>/<stick> with the global override.
- Printer (IPP/mDNS), scanner (sane-airscan) and Windows share browsing through the kiri zone on a real LAN, including WS-Discovery of Windows 10/11 shares in Dolphin and Samba NAS discovery.
- firewalld starts at first boot with DefaultZone=kiri and the zone loads. A zone naming a missing service fails to load; that is safe here because wsdd is a hard dependency, but it should be confirmed in a VM.
- systemctl preset of NetworkManager, ModemManager, bluetooth and firewalld inside a pacstrap/Calamares target.
- Windows Fast Startup behaviour with ntfs3 in linux-lts on real dual-boot hardware.

## kiri-branding

### Phase 4 / installer must

- Select the Plymouth theme in the ISO and target: 'plymouth-set-default-theme kirios', or Theme=kirios in /etc/plymouth/plymouthd.conf. Add the plymouth hook to mkinitcpio HOOKS, and 'splash' (plus 'quiet') to the kernel command line. kiri-branding deliberately does not do this.
- After an offline (unpackfs) install, run /usr/share/libalpm/scripts/kiri-branding on the target, without --hook (no pacman transaction happens there). Do it before Calamares' initcpio step, so the target initramfs embeds the kiriOS os-release.
- The live ISO's airootfs needs /etc/os-release to say kiriOS too. Installing kiri-branding into the airootfs via pacstrap does this through post_install. Check that archiso does not overwrite it afterwards.
- The live user, and users created by Calamares, get the kiriOS global theme and wallpaper from /etc/skel/.config/kdeglobals. Make sure the live-user creation copies skel. Users that already exist are not changed.
- When a future kiri-branding release changes the os-release text (adding HOME_URL/SUPPORT_URL once hosting exists), the hook rebuilds the initramfs once by itself. Also update kcm-about-distrorc Website= and the PKGBUILD url at that time.
- A UKI setup would also embed os-release in .osrel. kiriOS plans GRUB, so this does not apply. If UKIs are ever used, the same hook rebuild covers them through mkinitcpio -P.
- SDDM and the Calamares slideshow are not themed by this package. Phase 4's kiri-calamares-config can reuse /usr/share/kiri-branding/*.svg and the wallpaper PNGs.

### Still to verify (VM or real hardware)

- A real Plasma 6.8 session must confirm that a new user created from /etc/skel gets the kiriOS global theme and wallpaper on first login, that System Settings > Global Theme shows our fullscreenpreview.jpg, and that About this System shows the kiriOS name, logo and the 'Based on Arch Linux' variant.
- The wallpaper crop needs a visual check on real 4:3, 5:4 and 16:10 screens (verified only by arithmetic and one 16:9 render).
- The Plymouth two-step theme rendering (watermark position, throbber, password prompt for encrypted disks) needs a VM boot with the plymouth hook enabled.
- Running mkinitcpio -P from the hook on an os-release text change was tested only in a test root, where it is skipped. A real upgrade on a VM is needed once a release actually changes the text.
- pacman install, upgrade and removal of the built package were not run on a live system (host installs are forbidden). Only the scripts were exercised, against a temporary root.

## kiri-hwdetect

### Phase 4 / installer must

- The installer (Calamares shellprocess, run as root, not through pkexec) should call 'kiri-hwdetect --root <target> --config <offline pacman.conf> --install', or use '--packages' if it installs the packages itself. If it uses --packages, it must also run 'systemctl --root <target> enable switcheroo-control.service' when the list contains switcheroo-control.
- The Phase 5 offline repo on the ISO must contain every package kiri-hwdetect can pick, with their dependency closure: nvidia-open-lts, nvidia-utils, nvidia-580xx-dkms, nvidia-580xx-utils, linux-lts-headers (plus dkms and its build dependencies), nvidia-prime, switcheroo-control and vulkan-nouveau (optional; a missing one is not an error).
- The live ISO must include kiri-hwdetect (it is pulled in through kiri-meta), and the ISO build runs it from the live system against the target.
- Rebuild kiri-hwdetect whenever nvidia-utils changes version (Phase 8 CI), so the id lists stay current. Unknown newer ids are handled in the meantime.
- --install writes its log to <root>/var/log/kiri-hwdetect.log; the installer can show it if the install fails (exit 4).

### Still to verify (VM or real hardware)

- Real --install with pacman on an actual system (only simulated with a fake pacman and systemctl). Not yet checked: switching between the open and 580xx families on real NVIDIA hardware, DKMS building the 580xx module through pacman --sysroot inside a Calamares target, and whether pacman --sysroot with --config resolves file:// offline repo paths inside the target as expected.
- Whether Plasma shows 'Run on discrete GPU' once switcheroo-control.service is enabled on a real hybrid laptop.
- The kdialog GUI flow: progress-bar close over D-Bus, the pkexec password dialog text, and the restart via org.kde.Shutdown. This needs a Plasma VM.
- The full clean-chroot build through scripts/build-packages.sh, which has nvidia-utils as a makedepend. In the chroot nvidia-utils is installed, so the host-state tests in run-tests.sh (--check/--status) skip themselves there.
- The heuristic that an unknown id at or above 1e02 is Turing or newer relies on NVIDIA's numbering; it can only be confirmed when new cards appear.

## aur-printer-drivers

### Phase 4 / installer must

- GPL source obligation: each [kiri] GitHub release must upload the matching sources next to the binaries. These are splix-2.0.2.tar.xz, splix-ldflags.patch, brlaser-6.2.8.tar.gz and epson-inkjet-printer-escpr-1.8.10-1.src.rpm, plus the PKGBUILDs (makepkg --allsource for each package does this). Record the step in docs/RELEASE.md. splix is GPL-2.0-only; brlaser and escpr are GPL-2.0-or-later.
- The escpr source comes from Epson's CDN, which only serves the file to the user agent 'Firefox'. The mirrored source RPM is also the fallback if that URL changes; CI (packages.yml) should check it weekly.
- All three must be built into [kiri] before kiri-printing (which depends on them) and must be on the ISO for offline installs.

### Still to verify (VM or real hardware)

- None of the three packages has actually been built yet (building is the integrator's job). Still to confirm: that splix builds with GCC 16 and CUPS 2.4.20, that brlaser's ctest passes, that escpr's autoreconf/configure works with current autotools, and the full list of installed files. Run pacman -F again on the real file list after the build.
- Printing has not been tested on real printers: a Samsung/Xerox SPL laser (splix), a Brother monochrome laser (brlaser) and an Epson ESC/P-R inkjet (escpr). This needs hardware; record the results in docs/HARDWARE-TESTED.md.

## nvidia-580xx

### Phase 4 / installer must

- CORRECTED (replaces the writer's earlier note): kiri-hwdetect/Calamares must NOT rely on 'pacman -S --noconfirm' to swap drivers. pacman answers conflict questions with default No, so --noconfirm aborts the transaction. Use either (a) a separate removal step first, such as 'pacman -Rdd --noconfirm nvidia-utils opencl-nvidia nvidia-open nvidia-open-lts nvidia-open-dkms' for the ones installed, then 'pacman -S --needed --noconfirm nvidia-580xx-utils nvidia-580xx-dkms linux-lts-headers', or (b) a single 'pacman -S --needed --noconfirm --ask=4 nvidia-580xx-utils nvidia-580xx-dkms linux-lts-headers' (4 = ALPM_QUESTION_CONFLICT_PKG, which inverts the default to Yes). Do it as one snapper-protected step, and test it in the Calamares target, where unpackfs may have copied nvidia-utils/nvidia-open-lts from the live ISO.
- Swapping back from 580xx to nvidia-open-lts or nouveau needs the same treatment: remove nvidia-580xx-utils, nvidia-580xx-dkms and opencl-nvidia-580xx (if installed) explicitly, or use --ask=4.
- linux-lts-headers is not a dependency of nvidia-580xx-dkms. kiri-hwdetect must install it, and the offline ISO driver repo must carry nvidia-580xx-utils, nvidia-580xx-dkms, opencl-nvidia-580xx (optional), dkms, linux-lts-headers and the DKMS build toolchain (gcc, make and their deps) so an offline install can build the module.
- Phase 6 kiri-update: the modules compile against linux-lts 6.18.67 today, and none of the patches are kernel-compat patches. The next LTS series (or a big 6.18.y point release) could break the 580xx DKMS build, since NVIDIA maintains the legacy branch less actively. kiri-update must check 'dkms status' / build success for the new kernel before offering a reboot, and hold the linux-lts upgrade (or keep the old kernel bootable) if the build fails.
- Do not offer hybrid sleep in kiriOS power settings on 580xx machines (no nvidia-* helper is WantedBy systemd-hybrid-sleep.service, an upstream gap), or test it on real hardware first. Add this to docs/HARDWARE-TESTED.md, which is outside this package folder.
- multilib is off (D5): there is no lib32-nvidia-580xx-utils, so 32-bit Steam/Wine games will not get NVIDIA GL on 580xx machines. Document it; Flatpak Steam brings its own GL extension runtimes.
- Add the two allowlist lines to pkgs/upstream-overlap.allow (integrator).

### Still to verify (VM or real hardware)

- Full makepkg/makechrootpkg build of the current PKGBUILD in a clean chroot (the integrator builds it). Only metadata changed since the review build: two depends edits and the pkgdesc.
- The driver actually loading and running on real GTX 9xx/10xx/Titan V hardware: Plasma Wayland session, hardware cursor fix, suspend/resume with PreserveVideoMemoryAllocations, and the Maxwell UVM suspend fix. QEMU cannot emulate NVIDIA.
- The DKMS build running through dkms autoinstall inside a Calamares/pacstrap target (only a manual 'make modules' against 6.18.67 headers was tested), plus the initramfs/mkinitcpio interaction and the nouveau blacklist taking effect.
- The driver-swap command sequence (remove nvidia-utils/nvidia-open* then install 580xx, or --ask=4) inside a Calamares target and from the GUI re-detect button.
- Hybrid sleep on 580xx machines (no NVIDIA helper unit is hooked to systemd-hybrid-sleep.service).
## Before publishing [kiri] (Phase 8 / release)

- **GPL source offer:** splix, brlaser and epson-inkjet-printer-escpr are GPL. When their binaries are
  published (GitHub Releases), the release must also carry, or link exactly, the upstream source tarballs
  and our PKGBUILD/patches (the checksum-pinned `source=` URLs in `pkgs/aur/*/PKGBUILD`). The same applies
  to our own GPL-3.0-or-later packages: the PKGBUILD folders are the source.
- **NVIDIA 580xx:** redistribution of the unmodified driver is allowed; every patch carries the licence §2.5
  change notice and the LICENSE ships in each split package. Keep that when updating patches.
- **Artwork:** `pkgs/kiri-branding/LICENSE-artwork` is a placeholder until the owner chooses the licence.
