# WSL Box mounts: Claude sees only two Box folders

**Goal (owner):** Claude may read `Box/Donald Regula Files/DPS_decommission/Bulk` (test-harness .isyntax files), may read and write `Box/Donald Regula Files/iSyntax_DICOM_Conversion_2026` (notes and examples the team reviews in Box), and must never touch anything else in Box.

**Why mounts and not only settings:** a mount is enforced by the kernel regardless of any Claude permission or sandbox setting. `drvfs` can only mount the whole Box folder (subdirectory mounts fail), so the whole Box is mounted out of reach and two bind mounts expose the folders.

```
/srv/.hidden            root:root 0700   (parent blocks the path for the normal user)
/srv/.hidden/Box        drvfs of C:\Users\regula\Box  (moved from /mnt/Box; the directory /mnt/Box has since been removed, so anything that still uses it fails with "No such file or directory")
/srv/box_view/Bulk                           bind of .../DPS_decommission/Bulk, read-only
/srv/box_view/iSyntax_DICOM_Conversion_2026  bind of .../iSyntax_DICOM_Conversion_2026, read-write
```

`/etc/fstab` lines (`\134` = backslash, `\040` = space, fstab only):

```
C:\134Users\134regula\134Box  /srv/.hidden/Box  drvfs  metadata,uid=1000,gid=1000,case=off,nofail  0  0
/srv/.hidden/Box/Donald\040Regula\040Files/DPS_decommission/Bulk  /srv/box_view/Bulk  none  bind,ro,nofail  0  0
/srv/.hidden/Box/Donald\040Regula\040Files/iSyntax_DICOM_Conversion_2026  /srv/box_view/iSyntax_DICOM_Conversion_2026  none  bind,nofail  0  0
```

`~/source/dregula/DpsBulk` and `~/source/dregula/iSyntax_DICOM_Conversion_2026` are symlinks to the two `/srv/box_view/...` mount points.

**Verified 2026-12-07 (as the normal user):** `ls /srv/.hidden/Box` is denied; Bulk lists 400 `.isyntax` files and is read-only; `iSyntax_DICOM_Conversion_2026` is writable; `/mnt/Box` (empty and write-refusing at first) was later removed entirely; `sudo -n` needs a password (so no passwordless remount). `/mnt/c/Users/regula/Box` returns an input/output error, so Box is not reachable through the `C:` mount.

**Caveats:** the guarantee needs sudo to stay password-protected. `nofail` means the mounts can be missing after a boot where Box Drive is not up yet (run `sudo mount -a`). Something other than `/etc/fstab` or `wsl.conf` used to mount `/mnt/Box` (not found in the usual shell, systemd or profile files); if `/mnt/Box` reappears after `wsl --shutdown` (it was removed 2026-12-07), find and disable it, because it would expose all of Box again. Windows programs (SlideScape, MicroDicom) use Windows paths and are unaffected.
