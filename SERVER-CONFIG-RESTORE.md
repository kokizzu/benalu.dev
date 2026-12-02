# Manual restoration of Benalu host configuration

The configuration archive is stored under `server-config-private/` with a matching `.sha256` file. It contains credentials, TLS private keys, host keys and application environment files. Keep both files in private storage, restrict the archive to mode `0600`, and use an encrypted location for any off-host copy. The directory is ignored by Git. Archive paths are relative to the server root. For an unpacked private copy, extract into the Git-ignored serverBackup/ directory so /var/bla/foo.sh lands at serverBackup/var/bla/foo.sh. Keep the extraction directory mode 0700.

## Capture and scope

Run `make inventory-server-config` to review the selection, then `make backup-server-config` from the repository root. The backup streams over SSH and verifies gzip integrity before publishing. It captures `/etc`, custom executables under `/usr/local/bin` and `/usr/local/sbin`, cron spool, Certbot work state, persistent timer stamps, and selected scripts, service files, environment files, Compose manifests and certificates under the application and administrator directories. The archive preserves numeric ownership, modes, symlinks, ACLs and extended attributes. Use `tar -tzf` to inspect the exact manifest.

This is a configuration snapshot. Provision operating-system packages, application releases, container images, database data and website assets separately. User SSH private keys without a configuration extension are outside the selection. Reissue or separately provision outbound backup credentials and verify the destinations' authorized keys. Review application-specific config stored outside the selected paths or in excluded data directories before cutover.

## Recovery order

1. Bring up a clean host with console access and a compatible OS release. Record package, runtime and container versions from the old host if it is available. Create required service users and groups before restoring files, comparing numeric IDs against the archived owners. Keep the replacement off public DNS until it is ready.
2. Transfer the private archive and checksum over an authenticated channel. Verify with `sha256sum -c <archive>.sha256`. As root, extract into an empty restricted staging directory using `tar --acls --xattrs --numeric-owner -xzf <archive> -C <staging-dir>`. Review `tar -tvzf <archive>` and check owners, modes and symlink targets in staging.
3. Restore selectively. Use the staged `/etc` as a reference and copy reviewed service configuration with attributes preserved. Reconcile system users, mounts, network settings, firewalls, SSH policy and host keys individually. Keep a console session open, validate SSH configuration with `sshd -t`, and prove a second login works before closing the original session.
4. Install app dependencies, Compose files, application environment files and custom scripts. Restore database archives with the appropriate database runbooks and reattach volumes before starting app services. Use `docker compose config --quiet` to validate manifests without printing expanded secrets. Confirm local app health and the ports that Nginx forwards to.
5. Restore the full Let's Encrypt tree together, including `archive`, `live`, `renewal` and `accounts`. `live` entries are symlinks into `archive`. Check that every configured certificate and key resolves on the live filesystem. Restore any application-managed certificates alongside their corresponding service configuration. Reissue expired or compromised certificates before public cutover. Verify the Certbot renewal method and its webroot, DNS credentials or deployment hook as appropriate.
6. Restore reviewed Nginx configuration, included snippets and enabled-site symlinks. Run `nginx -t` before reloading. Confirm each virtual host with a request to the new IP using the intended hostname and TLS SNI before changing DNS. Check that HTTP redirects, HTTPS certificate chains and upstream routes work.
7. Restore custom systemd units and cron entries after their dependencies are ready. Run `systemctl daemon-reload`, inspect each unit, then enable the required services and timers. Confirm only one scheduler is responsible for each database export, and check first-run logs and archive integrity. Review persistent timer stamps before reusing them, as enabling a persistent timer can trigger a missed run immediately.
8. Keep the old service or a rollback copy available through cutover. Record restored files and deviations. Confirm TLS renewal, scheduled backups, application health and log routing before decommissioning the old host.

No restore was performed against production when creating the snapshot.

## Daily PostgreSQL exports

Persistent systemd timers run daily for unleash2, yod, data3luwes, and data4luwes from 03:00 Singapore time with up to 15 minutes of random delay. The disabled legacy data2 job stays disabled. The data4 timer retries while its source DNS is unavailable.

Restore the private /root/db_backup.sh connection configuration and its referenced SSH material first. Keep this file root-only. The worker reads export commands from it. Leave the old loop stopped. Restore /root/backup separately from database backup storage. Run `make install-daily-database-backups` from this checkout once the server is reachable. Run `make inspect-daily-database-backups` to check timers, archives, and journal results. `make smoke-daily-database-backups` starts the two smaller exports.

The worker validates the XZ stream and PostgreSQL format before publishing. When available, pg_restore also reads the new dump. The worker prunes older files for that database only after finding three valid archives. The journal records the exact retention selection before pruning. Newer invalid files encountered during selection remain available for investigation. Failed exports leave previous archives intact.
