# CB1 GPU clock service

A small Kodi service add-on for [LibreELEC CB1](https://github.com/CroqueMr/libreelec-CB1) on AMD Vega APUs. It raises the GPU clocks while video plays and returns them to `auto` when playback stops.

This is a community add-on. It is not part of the CB1 project.

## The problem

On a Ryzen 5 3500U, a Dolby Vision Profile 7 FEL film lost about one frame every 16 seconds with the GPU on automatic clocks. Kodi's drop and skip counters did not show it. A kernel flip trace did, and so did the gap between `picture` and `presented` in the `DVBridge renderer summary` log lines.

The driver's default power profile raises the clock only when the GPU is about 70% busy. That leaves too little margin for heavy frames.

## What it does

| State | GPU clock minimum | Memory clock | Power profile |
|---|---|---|---|
| Dolby Vision, or GPU at least 30% busy (30 s hold) | 700 MHz | Top level | `COMPUTE` |
| Lighter video | 400 MHz | Top two levels | `COMPUTE` |
| Paused, stopped, or Kodi exits | `auto` | `auto` | Default |

If the driver refuses the minimum clock, the service sets the performance level to `high`. That runs hotter.

## Why not lock the GPU at full clock?

Same 6.5 minutes of the FEL film, one run each:

| Setting | Lost frames | Temperature |
|---|---|---|
| 1200 MHz | 28 | 84 °C steady |
| 700 MHz minimum | 3 | 80.6 °C average, one 90 °C peak |

An earlier viewing of about the same scenes at 1200 MHz lost 5 frames in 7 minutes, so results vary between runs.

These runs used simpler, earlier versions of the service. With version 2.0.0 and the [other tuning](TUNING.md), two Profile 8 films lost 0 frames in 124 minutes and 1 frame in 104 minutes. A different Profile 7 FEL film lost 2 frames in 25.5 minutes of steady playback, at 74–84 °C in a 60-second sample. That count leaves out the start and the first 30 seconds after a pause. **The FEL film in the table has not been retested on version 2.0.0.**

## Before you install

- Tested on one machine only: GMKtec G10 Pro, Ryzen 5 3500U / Vega 8 (SMU10), CB1-R2.3.0.
- The clock values suit that chip. For another GPU, edit `LIGHT_MIN_MHZ` and `HEAVY_MIN_MHZ` at the top of `service.py`.
- Power profile numbers can differ between GPUs. Make sure that 5 is `COMPUTE`, or change `POWER_PROFILE_COMPUTE`:

```bash
cat /sys/class/drm/card*/device/pp_power_profile_mode
```

- Watch your temperatures. Use this at your own risk.

## Install

1. Download the zip from [Releases](../../releases/latest) and copy it to the box.
2. In Kodi, allow unknown sources, then go to Add-ons > Install from zip file.
3. If it does not start, enable it under My add-ons > Services.

## Check that it works

Run these over SSH during playback:

```bash
grep gpuclock /storage/.kodi/temp/kodi.log
cat /sys/class/drm/card*/device/pp_dpm_sclk
```

## Remove

Disable or uninstall the add-on. The clocks return to `auto`.

## Other tuning

[TUNING.md](TUNING.md) lists the other changes on the same box, with the config for each.

## License

[MIT](LICENSE)
