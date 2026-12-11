# CachyOS repository policy (found 2026-12-08)

**Resolved 2026-12-08: the owner chose option 3, rebase on plain Arch Linux (docs/PLAN.md v2).**

Source: CachyOS wiki, `src/content/docs/policy/repository_policy.md` and
`trademark_policy.md` (github.com/CachyOS/wiki, last change 2026-12-03).

## What it says (paraphrased)

- **Redistribution** means putting the CachyOS repository, or packages obtained from it,
  into a distributed OS image or sysroot. It *also* covers a Linux distribution
  providing tools or official docs that enable the CachyOS repository.
- Redistribution is authorised **only to the CachyOS team**. Other distributions,
  explicitly including other Arch-based ones, are **strictly prohibited** without
  authorisation.
- Only CachyOS and Arch users are supported. End users and unchanged third-party
  mirrors are not subject to the redistribution rule.
- Trademark policy: plain-text "based on CachyOS" is allowed, as long as CachyOS is
  not part of our name, logo or branding. The CachyOS name and logo must not appear
  as our branding (boot screen, installer, `os-release`, system info).

## What it means for kiriOS

| Part of the plan | Status under the policy |
|---|---|
| `[kiri]` repo with only our own packages | Fine (no CachyOS packages in it) |
| `kiri-*` meta-packages installed by a CachyOS user on their own CachyOS system | Very likely fine: the user is a CachyOS user using CachyOS repos |
| kiriOS ISO containing CachyOS packages (Phase 4) | **Prohibited without permission** |
| Offline package cache of CachyOS packages on the ISO (Phase 5) | **Prohibited without permission** |
| Installed "kiriOS" systems pointing at CachyOS repos | **Prohibited without permission** (tools/docs enabling the repo in another distribution) |
| "Based on CachyOS" in About/docs | Allowed (plain text, not in our name or logo) |

## Options (decision needed from the project owner)

1. **Ask CachyOS for written permission** (admin@cachyos.org), explaining the
   non-profit Pacific use case. The owner sends this, not Claude. Pauses Phases 4–5.
2. **"kiri for CachyOS" add-on instead of a distro:** users install stock CachyOS from
   the CachyOS ISO, then add `[kiri]` and `kiri-meta`. No CachyOS packages are
   redistributed, and no rebranding of the OS (it stays CachyOS + kiri add-ons). The
   offline install and own-ISO goals are lost unless CachyOS agrees.
3. **Rebase on plain Arch Linux** (Arch permits derivatives): our own archiso profile,
   Arch repos and Arch kernels (`linux`, `linux-lts`), no chwd (NVIDIA via
   `nvidia-open` / AUR legacy branches, which needs our own detection), no CachyOS kernel tuning.
   Keeps every CLAUDE.md goal (own ISO, offline install), but changes the base.

Phase 3 packages work in all three options, with small changes to dependencies:
`chwd`, `onlyoffice-bin` and `linux-cachyos-lts` come from `[cachyos]`.
