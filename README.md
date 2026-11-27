# Hepta for Home Assistant

Control [Hepta](https://hepta.stream) - your own media server for every screen - from Home Assistant.

- **Every open Hepta app and linked TV is a media player.** See what is playing (title, artwork, progress), and play, pause, seek, change volume, skip to the next episode or stop.
- **Start a movie, episode, show or album** on a TV from a dashboard, script or automation. A show starts at the next unwatched episode, and a movie resumes where you left off.
- **Your libraries in the Media panel.** Browse Hepta from Home Assistant and play titles on any speaker or TV it knows (Chromecast, Sonos, Apple TV...).
- **Sensors:** what is playing now, streams being transcoded for a device, movies, shows, episodes, albums, songs and photos, library scans, and whether each Hepta Sync app (QNAP, UNAS Pro, PC) is online.
- **Button:** scan the libraries now.
- Found automatically on your network (zeroconf). Linked with a 6-character code, like a TV - no passwords stored in Home Assistant.

## Install

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=sevanstechnology&repository=hepta-home-assistant&category=integration)

1. Click the button above (or in HACS choose **⋮ › Custom repositories**, add
   `https://github.com/sevanstechnology/hepta-home-assistant` with the type **Integration**).
2. Choose **Download**, then restart Home Assistant (**Settings › System › Restart**).

Without HACS: copy `custom_components/hepta` into your Home Assistant `config/custom_components/` folder and restart.

Requires Home Assistant 2025.1 or newer (the Hepta icon shows from 2026.3) and Hepta 2026.11 or newer.

## Set up

[![Open your Home Assistant instance and start setting up Hepta.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=hepta)

1. **Settings › Devices & services.** Hepta usually shows up as *Discovered*. Otherwise choose **Add integration › Hepta** and enter the address you open Hepta with, for example `http://192.168.1.20:7777` or `https://my.hepta.stream`.
2. Home Assistant shows a code. In Hepta, open **Admin › Smart home › Enter a link code** and type it in. Home Assistant finishes by itself.

Prefer a token? In **Admin › Smart home** choose *Create a token* and paste it into the optional token box instead.

To disconnect, choose **Unlink** in Admin › Smart home. Home Assistant then asks you to link again.

> Running Hepta in Docker Desktop on Windows or macOS? Discovery does not cross Docker Desktop's network, so add Hepta by address instead.

## Examples

Pause the movie when someone rings the doorbell:

```yaml
automation:
  - alias: Pause Hepta for the doorbell
    triggers:
      - trigger: state
        entity_id: binary_sensor.front_doorbell
        to: "on"
    actions:
      - action: media_player.media_pause
        target:
          entity_id: media_player.living_room_tv
```

Dim the lights when a movie starts, and bring them back on pause:

```yaml
automation:
  - alias: Movie lighting
    triggers:
      - trigger: state
        entity_id: media_player.living_room_tv
        to: playing
        id: play
      - trigger: state
        entity_id: media_player.living_room_tv
        from: playing
        id: stop
    actions:
      - choose:
          - conditions: [{ condition: trigger, id: play }]
            sequence: [{ action: light.turn_on, target: { area_id: living_room }, data: { brightness_pct: 10 } }]
          - conditions: [{ condition: trigger, id: stop }]
            sequence: [{ action: light.turn_on, target: { area_id: living_room }, data: { brightness_pct: 70 } }]
```

Start a title on a TV (use the media browser on the player card to find titles):

```yaml
action: media_player.play_media
target:
  entity_id: media_player.living_room_tv
data:
  media_content_type: movie
  media_content_id: "<hepta item id>"
```

## What Home Assistant can see

The integration only talks to your Hepta server, on your network. Its token can read what is playing and the library, send playback commands and start scans. It cannot open the admin console, change settings, or see passwords, cloud storage keys or other tokens. Unlink it at any time in Admin › Smart home.

## Support

[Issues](https://github.com/sevanstechnology/Hepta/issues) · [hepta.stream](https://hepta.stream)

© 2026 Sevans Technology
