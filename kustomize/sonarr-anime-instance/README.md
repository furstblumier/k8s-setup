# Sonarr Anime library layout

Sonarr Anime's root folder is `/media/anime/series`. Anime movies are managed
by the separate Radarr Anime instance under `/media/anime/movies`.
Both mount the same NAS media tree at `/media`; the parent `/media/anime`
must not be registered as a Sonarr root or a Jellyfin TV-library path.

The nine existing series were moved using Sonarr's bulk move API after a
Sonarr config backup. All paths were updated; the before/after inventories
matched at 650 files and 1,405,757,244 KiB allocated. No media was downloaded
again. The obsolete Sonarr `/media/anime` root-folder registration was removed.

Jellyfin's existing `Anime` TV library was updated to `/media/anime/series`;
its separate `Anime Movies` library points to `/media/anime/movies`. Realtime
monitoring was paused during the move and restored afterward, followed by a
library scan. Seerr's library list was refreshed without enabling its existing
disabled Anime toggle or the new Anime Movies toggle.

Sonarr Anime keeps its existing qBittorrent category `anime-sonarr`; Radarr
Anime uses `anime-radarr` so that neither imports the other's downloads.
For Radarr's runtime setup and recovery notes, see
`../radarr-anime-instance/README.md`.
