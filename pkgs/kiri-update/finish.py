"""finish (design §4.5). Nothing is trusted from pacman's exit code alone.

Checks:
  1. pacman -Qu against the real sync DBs is empty; pacman -Dk passes
  2. per /usr/lib/modules/*/pkgbase: /boot/vmlinuz-<base> exists and is not
     sparse (rewritten if it is), its version string matches the modules dir,
     and the initramfs is newer than "started" when kernel/initramfs inputs changed
  3. DKMS: `dkms status -k <kver>` installed for each module, else one
     `dkms autoinstall -k <kver>` and check again
  4. grub-script-check /boot/grub/grub.cfg
Pass (in this order, so no "After update" snapshot contains a recovery file):
  journal checks_ok (still "installed") -> remove kiri-recovery.cfg + btrfs sync
  -> journal checks-passed -> post snapshot
  -> start grub-btrfsd -> rm sync.bak -> journal done (each step idempotent; the
  boot service re-runs them after a power cut in checks-passed)
  then: Flatpak deploy, paccache, old roots, notify
Fail: journal failed-checks with the reasons; the recovery file is KEPT.
"""

import glob
import os
import re
import shutil

from .codes import KiriError
from .paths import P
from . import (config as configmod, disk, grubrecovery, journal, plan as planmod, snapper,
               state, testpause, util)
from .util import PACMAN_Q


def kernels():
    """[(kver, pkgbase)] from /usr/lib/modules/*/pkgbase."""
    out = []
    for f in sorted(glob.glob(os.path.join(P.MODULES, "*", "pkgbase"))):
        try:
            with open(f, encoding="utf-8") as fh:
                base = fh.read().strip()
        except OSError:
            continue
        if re.fullmatch(r"[a-z0-9._+-]{1,64}", base):
            out.append((os.path.basename(os.path.dirname(f)), base))
    return out


_DKMS_LINE = re.compile(r"^\s*([^\s/,:]+)/([^\s,:]+)(?:,\s*([^,:]+?)(?:,\s*([^,:]+?))?)?:\s*(\S+)")


def dkms_status_ok(text: str, kver: str) -> bool:
    """Pure: every DKMS module is "installed" for kver (no modules is OK).

    dkms 3.4 prints a module that is not built for the asked kernel as
    "<mod>/<ver>: added" (or ": broken"), with NO kernel field, so every
    module line counts. Only a line that names ANOTHER kernel is skipped."""
    ok = True
    for line in text.splitlines():
        m = _DKMS_LINE.match(line)
        if not m:
            continue                  # warnings and other text: not a module line
        kernel, status = m.group(3), m.group(5)
        if kernel is not None and kernel.strip() != kver:
            continue
        if kernel is None or status != "installed":
            ok = False
    return ok


def check_kernels(started_ts: float, initramfs_expected: bool):
    reasons = []
    for kver, base in kernels():
        vmlinuz = os.path.join(P.BOOT, "vmlinuz-" + base)
        if not os.path.isfile(vmlinuz):
            reasons.append({"code": "kernel-missing", "kernel": base})
            continue
        if disk.is_sparse(vmlinuz):
            disk.rewrite_nonsparse(vmlinuz)
            disk.btrfs_sync("/")
        v = disk.kernel_version(vmlinuz)
        if v is not None and v != kver:
            reasons.append({"code": "kernel-version-mismatch", "kernel": base, "image": v,
                            "modules": kver})
        img = os.path.join(P.BOOT, "initramfs-%s.img" % base)
        if not os.path.isfile(img):
            reasons.append({"code": "initramfs-missing", "kernel": base})
        elif initramfs_expected and os.path.getmtime(img) < started_ts:
            reasons.append({"code": "initramfs-old", "kernel": base})
    return reasons


def check_dkms():
    if not util.have("dkms"):
        return []
    reasons = []
    for kver, _base in kernels():
        st = util.run(["dkms", "status", "-k", kver], timeout=300).stdout
        if dkms_status_ok(st, kver):
            continue
        testpause.point("finish-dkms")
        util.run(["dkms", "autoinstall", "-k", kver], timeout=3600)
        st = util.run(["dkms", "status", "-k", kver], timeout=300).stdout
        if not dkms_status_ok(st, kver):
            reasons.append({"code": "dkms", "kernel": kver, "status": st.strip()[-500:]})
    return reasons


def qu_failed(rc: int, stderr: str) -> bool:
    """Pure: pacman -Qu exits 1 with no output when nothing is out of date, so
    only an "error:" line (or another exit code) means the query failed."""
    return rc not in (0, 1) or any(ln.startswith("error:") for ln in (stderr or "").splitlines())


def checks(j):
    reasons = []
    qu = util.run(PACMAN_Q + ["-Qu"], timeout=300)
    left = [ln for ln in qu.stdout.splitlines() if ln.strip() and "[ignored]" not in ln]
    if left:
        reasons.append({"code": "upgrades-left", "packages": left[:20]})
    elif qu_failed(qu.returncode, qu.stderr):
        # An empty stdout proves nothing if pacman itself failed.
        reasons.append({"code": "pacman-qu", "output": qu.stderr.strip()[-500:]})
    dk = util.run(PACMAN_Q + ["-Dk"], timeout=600)
    if dk.returncode != 0:
        reasons.append({"code": "pacman-dk", "output": (dk.stdout + dk.stderr).strip()[-800:]})
    started = util.parse_iso(j.get("started"))
    reasons += check_kernels(started.timestamp() if started else 0,
                             planmod.needs_initramfs(j.get("targets", [])))
    reasons += check_dkms()
    gc = util.run(["grub-script-check", P.GRUB_CFG], timeout=60)
    if gc.returncode != 0:
        reasons.append({"code": "grub-cfg", "output": (gc.stderr or gc.stdout).strip()[-500:]})
    return reasons


def mark_checks_ok(j) -> dict:
    """Before journal checks-passed: record checks_ok in the journal (fsync),
    then remove the recovery file durably. A cut before checks_ok is written
    leaves the safety copy as the default (Repair still works); a cut after it
    lets the boot service see "installed + checks_ok" on the normal @ and
    complete the pass. So the safety copy is never the default while the
    journal says checks-passed (it would boot forever with nothing to repair)."""
    disk.btrfs_sync("/")                 # pacman's changes are on disk before we say so
    j = dict(j, checks_ok=util.now_iso())
    journal.write(j)
    if not j.get("unprotected"):
        grubrecovery.remove()
        disk.btrfs_sync("/")
    return j


def complete_pass(j) -> dict:
    """§4.5 steps 5.2-5.6. Idempotent: the boot service re-runs them.
    Accepts "installed" with checks_ok (cut between checks_ok and checks-passed)."""
    if j.get("phase") == "installed":
        if not j.get("checks_ok") or j.get("pacman_rc") != 0:
            raise KiriError("usage", {"reason": "phase", "phase": "installed"})
        j = journal.transition(j, "checks-passed")
    if not j.get("unprotected"):
        grubrecovery.remove()
        disk.btrfs_sync("/")             # recovery file gone on disk before the post snapshot
        n = j.get("pre")
        if n is not None:
            snaps = snapper.list_snapshots()
            if not any(s["type"] == "post" and s["pre"] == n for s in snaps):
                snapper.create_post(n, j["id"])
        util.run(["systemctl", "start", "grub-btrfsd.service"], timeout=120)
    if os.path.isdir(P.SYNC_BAK):
        shutil.rmtree(P.SYNC_BAK)
    j = journal.transition(j, "done")
    state.update(last_full_update=util.now_iso())
    return j


def housekeeping(j, plan, cfg) -> dict:
    """Pass steps 5.7-5.10. Failures here never undo the system update."""
    out = {"apps": None}
    flat = (plan or {}).get("flatpak") or {}
    if flat.get("ops") and cfg.getbool("flatpak.include_in_updates"):
        from . import apps
        try:
            if flat.get("pulled"):
                apps.deploy(flat["ops"])
                out["apps"] = "deployed"
            else:
                out["apps"] = "not-downloaded"
        except KiriError as e:
            out["apps"] = e.code
    util.run(["paccache", "-rk2"], timeout=1800)
    util.run(["paccache", "-ruk0"], timeout=1800)
    if not j.get("unprotected"):
        try:
            from . import restore
            with restore.top_mount() as T:
                restore.cleanup_old_roots(T)
        except KiriError as e:
            util.log("old roots not cleaned: %s" % e.code)
    if plan:
        plan = dict(plan, installed=util.now_iso(), count=0, packages=[], download_bytes=0)
        state.save_plan(plan)
    state.notify()
    return out


def run(jid: str) -> dict:
    cfg = configmod.load()
    j = journal.load()
    if not jid or j.get("id") != jid:
        raise KiriError("usage", {"reason": "journal-id"})
    if j.get("phase") == "checks-passed" or (j.get("phase") == "installed" and j.get("checks_ok")):
        j = complete_pass(j)
        return {"phase": j["phase"], **housekeeping(j, state.load_plan(), cfg)}
    if j.get("phase") != "installed" or j.get("pacman_rc") != 0:
        raise KiriError("usage", {"reason": "phase", "phase": j.get("phase")})
    util.atomic_write_json(P.PROGRESS, {"stage": "checking", "updated": util.now_iso()}, 0o644)
    reasons = checks(j)
    if reasons:
        journal.transition(j, "failed-checks", reasons=reasons)
        raise KiriError("checks-failed", {"reasons": reasons})
    j = mark_checks_ok(j)
    j = journal.transition(j, "checks-passed")
    testpause.point("checks-passed")
    j = complete_pass(j)
    plan = state.load_plan()
    out = housekeeping(j, plan, cfg)
    util.remove(P.PROGRESS)
    from .install import remedy_args
    forced = remedy_args(((plan or {}).get("hold") or {}).get("remedies") or [])[2]
    out.update({"phase": "done",
                "restart_needed": bool((plan or {}).get("restart_needed")) or forced})
    return out
