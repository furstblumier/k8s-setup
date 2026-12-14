# Radarr Anime

URL: https://radarr-anime.magi.furst.blue

This independent Radarr instance uses the `radarr` namespace, its own 5 GiB
NVMe/TCP config PVC, and the same NAS `/media` mount as Sonarr Anime.

## Runtime configuration

The following settings were configured and connection-tested through the
application APIs; they live in the applications' databases, not Helm values:

- Movie root: `/media/anime/movies`.
- qBittorrent: `qbit-instance.qbit:8080`, using the existing download-client
  account and the dedicated category `anime-radarr` (Sonarr uses `anime-sonarr`).
- Prowlarr application: `Radarr-Anime`, internal URL
  `http://radarr-anime-instance.radarr:7878`, full sync, `anime` tag, movie and
  anime categories. Currently synced/tested: Nyaa.si and Tokyo Toshokan.
  The existing Nyaa.land mirror is unavailable (also a pre-existing Sonarr
  warning) and was not synced to this instance. Manage synced indexers in
  Prowlarr, not manually in Radarr.
- Select **Remux-1080p - Anime** when adding a movie. This adapts Sonarr Anime's
  quality grouping, upgrades, 44 scored custom formats, and size limits.
  Sonarr/Radarr source, language, quality and remux IDs were mapped rather
  than copied blindly. Minimum custom-format score: 100; upgrade cutoff
  score: 10,000. The profile uses original audio language.
- Hardlinks enabled; proper/repack preference follows Sonarr Anime. Movie
  naming follows the existing non-anime Radarr instance.
- Forms authentication is required on all addresses. The initial local admin
  credentials are in `~/.config/radarr-anime/credentials.json` (mode 0600),
  outside this repository. Do not commit credentials or application API keys.

No movies were added or downloaded during initial setup. Existing compilation
movie torrents were not imported, moved between download categories, or deleted.

## Libraries and recovery

The shared parent is `/media/anime`, with separate `series/` and `movies/`
subfolders. Sonarr Anime uses only `/media/anime/series`. Jellyfin's `Anime`
TV library points there; its separate `Anime Movies` movie library points to
`/media/anime/movies`. Seerr has discovered both libraries, but its anime
library toggles remain disabled; existing enabled Movies/Shows settings were
not changed. No Seerr anime-movie request routing was configured.

The manifests recreate an empty instance, not runtime settings. Maintain
consistent backups of this config PVC and Prowlarr's config, plus the private
admin credentials. Never write secrets into these manifests or clone another
instance's live database.
