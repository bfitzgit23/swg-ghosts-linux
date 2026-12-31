# Security

This document describes the security-relevant behaviour of `swg-ghosts-linux`:
what it downloads, where it stores data, when it needs elevated privileges, and
how to verify a release.

## What the tool does (and does not do)

- It is a **shell/Python installer and launcher wrapper**. It does not ship its
  own game binary; it downloads the official SWG Ghosts launcher from
  `swg-ghosts.online` and runs it through a pinned Proton runner.
- It **never runs the game or the launcher as root**. Elevated privileges
  (`pkexec` / passwordless `sudo`) are used only to install system packages.
- It does not collect or transmit telemetry. Network access is limited to:
  - `swg-ghosts.online` and `212.28.185.14.sslip.io` (manifest, launcher
    updates and game files, via the
    local TLS proxy)
  - `repo.steampowered.com` (requested by the launcher through the local TLS
    proxy) and the Steam Linux Runtime downloaded by UMU
  - GitHub releases (`github.com/bfitzgit23/swg-ghosts-linux`, runner, WebView2
    and UMU assets), the Git fetch for the update prompt and the Steam icon
    (only when you use `steam-add`)

## Local TLS proxy

`scripts/tls-proxy.py` listens on `127.0.0.1:18080` only and terminates TLS
with a self-signed certificate authority generated into the state directory
(`$SWG_XDG_STATE_HOME/swg-ghosts-linux/tls/`, mode `0700`). The CA key and
server key are written with mode `0600`. The proxy only forwards requests to
the allowed upstream hosts (`swg-ghosts.online`,
`212.28.185.14.sslip.io` and `repo.steampowered.com`); it does not relay
arbitrary traffic.

The Wine prefix is configured (via `prepare-tls-proxy.py`) to trust that CA, so
the Ghosts launcher's HTTPS requests are intercepted locally for caching and
resuming. Nothing leaves the machine through the proxy that would not have been
sent to `swg-ghosts.online` directly.

If you do not want the proxy, do not run `setup`/`start`; there is no
supported "direct" mode, because the launcher expects the proxy's cache and
resume behaviour.

## Downloads and integrity checks

Every downloaded archive is verified against a pinned SHA-256 before use:

- Proton runner: `SWG_PROTON_ARCHIVE_SHA256` (and `SWG_PROTON_URL`)
- UMU launcher: `SWG_UMU_ARCHIVE_SHA256` (archive) and `SWG_UMU_RUN_SHA256` (the
  `umu-run` file inside it)
- WebView2 runtime: `SWG_WEBVIEW2_ARCHIVE_SHA256`
- The Ghosts launcher: compared against the hash stored in
  `${SWG_STATE_DIR}/launcher-installed.sha256`

If a checksum does not match, setup aborts and the partial file is deleted.
Do not disable these checks. If you mirror the assets, keep the SHA-256 values
in sync or override them in `config/local.env`.

UMU is installed atomically (temporary file + rename) and re-verified after
installation; a managed copy whose bytes no longer match the pinned checksum is
reinstalled automatically.

## Data locations

| Path | Contents |
|---|---|
| `${SWG_PREFIX}` (default `~/Games/swg-ghosts`) | Wine prefix, launcher, game files |
| `${SWG_XDG_STATE_HOME}/swg-ghosts-linux` | TLS CA/keys, install markers, launcher hash |
| `${SWG_XDG_CACHE_HOME}/swg-ghosts-linux` | Downloaded archives and game-file cache |
| `${SWG_XDG_DATA_HOME}/lutris` | Lutris database and game config |
| `~/.local/share/applications/swg-ghosts.desktop` | Desktop entry (optional) |

The Wine prefix may contain credentials the Ghosts launcher stores (login
tokens). Treat the prefix directory like any other game prefix: do not share it,
and use `uninstall` (which can keep or delete the prefix) when handing over a
machine.

## Immutable / atomic distributions

On Fedora Atomic, Bazzite, Silverblue and Kinoite, missing packages are layered
with `rpm-ostree`, which requires a reboot. The tool never modifies the
running system image directly; it only queues layering and stops, asking you to
reboot and re-run setup.

## Verifying a release

Releases are published as Git tags on `develop`. To verify a checkout:

```bash
cd ~/swg-ghosts-linux
git log --oneline -1
git status --porcelain   # should be empty
bash tests/run.sh        # must print "All tests passed."
```

The runner and WebView2 assets are pinned by SHA-256 in `config/default.env`;
compare them against the values in the release notes before running setup on a
new machine.

## Reporting a security issue

Please do not open a public issue for a suspected vulnerability. Use GitHub's
private vulnerability reporting on the repository's "Security" tab
("Report a vulnerability") or the [support section](README.md#support-and-feedback)
for non-security questions. Include the output of
`./bin/swg-ghosts version` and `./bin/swg-ghosts doctor`, and the relevant
lines from `${SWG_XDG_STATE_HOME}/swg-ghosts-linux/` if applicable. Do not
attach the TLS private keys (`*.key`) or the Wine prefix.