"""A damaged keyring file from the office cache (VM test lan-cache rogue 2026-12-09, -12).

The keyrings_first `-Sw` also goes through the office cache. A corrupted
archlinux-keyring from a bad cache raised download-failed at once; the main
batches already fell back to the internet. Now the keyring step does too.
"""

from unittest import mock

from kiri_update.codes import KiriError
from kiri_update import check as checkmod, download, keyring, lan, locks, preflight, state, util

from kutest import RootTest

PKGS = [{"repo": "core", "name": "archlinux-keyring", "version": "20261204-1", "size": 10,
         "url": "http://c/core/os/x86_64/archlinux-keyring-20261204-1-any.pkg.tar.zst"},
        {"repo": "core", "name": "glibc", "version": "2.44-1", "size": 20,
         "url": "http://c/core/os/x86_64/glibc-2.44-1-x86_64.pkg.tar.zst"}]
PLAN = {"packages": PKGS, "keyrings_first": ["core/archlinux-keyring"], "installed_bytes": 1}
CORRUPT = "error: archlinux-keyring: signature from \"X\" is invalid\n" \
          "File /var/cache/pacman/pkg/archlinux-keyring-20261204-1-any.pkg.tar.zst is corrupted\n"


class TestKeyringStepCache(RootTest):
    def run_with(self, sw_results):
        calls, confs = [], []
        results = list(sw_results)

        def sw(G, args, stop, watch):
            calls.append((G, args[:2]))
            return results.pop(0) if results else (0, "")

        def conf(cfg, use_cache=True):
            confs.append(use_cache)
            return ("G-cache" if use_cache else "G-direct"), ({"cache": "10.0.2.2:9130"} if use_cache else {})
        query = [(PKGS, False)] + [([], False)] * 5
        with mock.patch.object(lan, "write_runtime_conf", side_effect=conf), \
                mock.patch.object(lan, "mark_bad") as bad, \
                mock.patch.object(checkmod, "query_sup", side_effect=query), \
                mock.patch.object(download, "_sw", side_effect=sw), \
                mock.patch.object(download, "_sw_batches", return_value=(0, "")), \
                mock.patch.object(download, "_cached_paths", return_value=[]), \
                mock.patch.object(download, "_unquarantine"), \
                mock.patch.object(preflight, "disk_rule"), \
                mock.patch.object(keyring, "prepare"), mock.patch.object(keyring, "kill_daemons"), \
                mock.patch.object(keyring, "extract_keyrings"), \
                mock.patch.object(keyring, "populate", return_value=True), \
                mock.patch.object(locks, "clear_staging_lock"), \
                mock.patch.object(state, "add_data_use"), \
                mock.patch.object(util, "sync_fs"), \
                mock.patch.object(download, "RETRY_WAIT", 0):
            r = download.system_download(mock.Mock(), PLAN, {"uuid": None}, download._Stop())
        return r, calls, confs, bad

    def test_corrupt_keyring_from_cache_falls_back_to_internet(self):
        r, calls, confs, bad = self.run_with([(1, CORRUPT), (0, "")])
        self.assertEqual([c[0] for c in calls], ["G-cache", "G-direct"])
        bad.assert_called_once()
        self.assertEqual(r, 30)

    def test_corrupt_twice_still_fails(self):
        with self.assertRaises(KiriError) as cm:
            self.run_with([(1, CORRUPT), (1, CORRUPT)])
        self.assertEqual(cm.exception.code, "download-failed")

    def test_network_error_is_retried(self):
        r, calls, _confs, bad = self.run_with([(1, "error: failed retrieving file: timeout"), (0, "")])
        self.assertEqual(len(calls), 2)
        bad.assert_not_called()
