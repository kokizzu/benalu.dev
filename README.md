
# [BenaluDev](//benalu.dev) Website

## Automatic Kostjc room updates

Every five minutes, `kostjc-room-feed.timer` starts a local export from
the Kostjc Tarantool container. Only room name, size, price and availability
go into `/var/www/html/rooms.json`. Invalid or empty exports leave the last
file intact. Changed data replaces the file atomically.

The boarding-house page requests the feed on load and every five minutes.
It keeps the bundled photos and amenities and uses the bundled listing until
the first successful refresh. A later request failure keeps the last good data.

Run `make test-room-state`, `make test-room-feed` and `make build-room-feed`.
Review `make preview-room-feed` for room changes and deployment hashes.
Run `make install-room-feed` to install the worker, systemd units and JS assets.
Use `make verify-room-feed` to compare deployed files and live data, and check
the timer and last service result. Unchanged data keeps its original file time.
To roll back, stop and disable the timer, then restore the previous matching
bundle and source map from `/var/backups/kostjc-room-feed/`.

## Setup WebServer

```
./setup_server.sh
```

## Deploy

```
./deploy.sh
```

## TODO

- fix CSS(es) naming and remove unused one especially in global.css
