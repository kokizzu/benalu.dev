.PHONY: inspect-room-state plan-room-state apply-room-state verify-room-state test-room-state
inspect-room-state:
	python3 -B scripts/room_state.py inspect

inspect-room-source:
	python3 -B scripts/room_state.py source

plan-room-state:
	python3 -B scripts/room_state.py plan

apply-room-state:
	python3 -B scripts/room_state.py apply

verify-room-state:
	python3 -B scripts/room_state.py verify

test-room-state:
	python3 -B scripts/test_room_state.py

# Periodic Kostjc room feed
.PHONY: test-room-feed preview-room-feed install-room-feed verify-room-feed build-room-feed
test-room-feed:
	python3 -B scripts/test_room_feed.py
	node scripts/test_room_feed.mjs

preview-room-feed install-room-feed verify-room-feed build-room-feed:
	python3 -B scripts/room_feed_admin.py $(patsubst %-room-feed,%,$@)

inspect-price-units:
	python3 -B scripts/room_state.py units

build-room-state:
	python3 -B scripts/publish_rooms.py build

review-room-publication:
	python3 -B scripts/publish_rooms.py review

push-room-publication:
	python3 -B scripts/publish_rooms.py push

preview-room-upload:
	python3 -B scripts/publish_rooms.py preview

upload-room-state:
	python3 -B scripts/publish_rooms.py upload
.PHONY: inventory-server-config backup-server-config
inventory-server-config:
	python3 -B scripts/server_config_backup.py inventory

backup-server-config:
	python3 -B scripts/server_config_backup.py capture
review-server-config-backup:
	python3 -B scripts/server_config_backup.py review

publish-server-config-backup:
	python3 -B scripts/server_config_backup.py publish

.PHONY: inspect-daily-database-backups install-daily-database-backups retire-legacy-database-backups publish-daily-database-backups
inspect-daily-database-backups:
	python3 -B scripts/database_backup_admin.py inspect
install-daily-database-backups:
	python3 -B scripts/database_backup_admin.py install
smoke-daily-database-backups:
	python3 -B scripts/database_backup_admin.py smoke
test-daily-database-backups:
	python3 -B scripts/database_backup_admin.py test
retire-legacy-database-backups:
	python3 -B scripts/database_backup_admin.py retire
publish-daily-database-backups:
	python3 -B scripts/database_backup_admin.py publish
