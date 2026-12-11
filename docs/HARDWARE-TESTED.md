# Hardware tested

Fill this in on real machines (Phase 9: owner and local IT staff). Nothing below has been tested on real hardware yet;
Phase 3 was tested on a fresh Arch Plasma root in a chroot (docs/test-results/phase3-arch/).

## Computers

| Machine | Boot live | Offline install | Graphics driver chosen by kiri-hwdetect | Wi-Fi | Sound | Webcam | Suspend/resume | Print test page | Scan | .docx/.xlsx/.pptx | Zoom/Teams in browser | Update + rollback | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Old Intel laptop (4th–8th gen) | | | | | | | | | | | | | |
| AMD Ryzen laptop | | | | | | | | | | | | | |
| Desktop, older NVIDIA (GTX 9xx/10xx) → expect NVIDIA 580xx | | | | | | | | | | | | | |
| Desktop, recent NVIDIA (RTX) → expect nvidia-open-lts | | | | | | | | | | | | | |
| Laptop, Intel + NVIDIA (hybrid) → expect driver + nvidia-prime + switcheroo-control | | | | | | | | | | | | | |

Run "Check my graphics driver" (kiri-hwdetect) from the app menu and note what it says.

**"Update + rollback" on real hardware** (what the VMs could not prove, docs/test-results/phase6/):
1. Start a big update from **Updates** and pull the power cord (laptop: battery out or held
   power button) while it says "Installing". Switch on with no key pressed: the safety copy must
   start by itself within about 30 s. Then **Repair**, then **Finish the update**.
2. Laptop on battery below 50 % and no charger: **Install** must refuse and say why.
3. On an NVIDIA desktop: after the update, the desktop still starts with the NVIDIA driver.

**Also check on any machine with Windows:** a Windows drive with Fast Startup on opens
read-only with the plain message from Welcome to kiriOS (docs/test-results/phase7/).

## Printers and scanners: how each brand works

kiriOS tries these in order (details: `pkgs/kiri-printing/PKGBUILD`):

1. **Driverless** (most printers sold since about 2015): IPP Everywhere / AirPrint network
   printers are found automatically; USB printers work the same way through `ipp-usb`.
   Scanners on the same devices work through `sane-airscan`. No driver needed.
2. **Free drivers shipped by kiriOS**

| Brand | Driver | Where it comes from |
|---|---|---|
| HP | `hplip` | Arch |
| Samsung (older SPL lasers) | `splix` | built into `[kiri]` from OpenPrinting source |
| Brother (mono lasers) | `brlaser` | built into `[kiri]` from upstream source |
| Epson (ESC/P-R inkjets) | `epson-inkjet-printer-escpr` | built into `[kiri]` from Epson's source |
| Canon, Kyocera, Ricoh, Xerox, Lexmark, others (PostScript/PCL) | `gutenprint`, foomatic PPDs | Arch |

3. **Vendor drivers we may not redistribute** (licence forbids it). They are never on the ISO;
   the welcome app explains this and links to the maker's download page (owner decision, Phase 7). Set these printers up
   driverless (network IPP or USB with ipp-usb).

| Brand | Vendor driver | When it's needed |
|---|---|---|
| Epson | `epson-inkjet-printer-escpr2` | newer Epson inkjets not covered by escpr |
| Epson | `epsonscan2` | Epson scanners that aren't driverless |
| HP | HP binary plugin (`hplip-plugin`) | some LaserJet MFPs (scan/fax, some printing) |
| Canon | `cnijfilter2`, `cnrdrvcups-lb` | Canon inkjets / UFR II lasers without IPP Everywhere |
| Kyocera | `kyocera-cups` | some Kyocera models without driverless support |

| Printer / scanner model | Connection | Found automatically? | Driver used | Test page | Scan | Notes |
|---|---|---|---|---|---|---|
| | | | | | | |
