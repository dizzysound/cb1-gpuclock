# Other tuning on the same box

GMKtec G10 Pro, Ryzen 5 3500U / Vega 8, one 16 GB memory module (single channel), CB1-R2.3.0.

These changes went in together, so the effect of each one on playback was not measured separately. No wattage was measured, so energy effects are estimates. Back up each file before you change it.

## Boot options

Append to the `APPEND` line in `/flash/syslinux.cfg`. Remount `/flash` read-write first.

```
tsc=reliable clocksource=tsc nmi_watchdog=0
```

The kernel had fallen back to the slow HPET clock. With TSC, one time call went from 1,792 ns to 210 ns.

**Caution:** `tsc=reliable` turns off the kernel's own TSC checks. Use it only if you have confirmed that the TSC is stable on your machine.

## Kernel settings

`/storage/.config/sysctl.d/99-kodi-perf.conf`

```
net.core.rmem_max = 16777216
net.core.wmem_max = 16777216
net.core.rmem_default = 1048576
net.core.wmem_default = 1048576
net.ipv4.tcp_rmem = 4096 524288 16777216
net.ipv4.tcp_wmem = 4096 131072 16777216
net.core.netdev_max_backlog = 4096
net.ipv4.tcp_slow_start_after_idle = 0
net.ipv4.tcp_mtu_probing = 1
vm.dirty_background_bytes = 16777216
vm.dirty_bytes = 67108864
vm.vfs_cache_pressure = 50
```

`/storage/.config/sysctl.d/swappiness.conf` (this name is needed to override the system file)

```
vm.swappiness = 1
```

## Kodi process

`/storage/.config/system.d/kodi.service.d/99-perf.conf`

```ini
[Service]
Nice=-10
IOSchedulingClass=best-effort
IOSchedulingPriority=0
LimitMEMLOCK=infinity
```

`/storage/.config/kodi.conf` (only if you do not use PulseAudio, for example for Bluetooth audio)

```
KODI_AUDIO_ARGS="--audio-backend=alsa"
```

## Kodi settings

| Setting in `guisettings.xml` | Before | After |
|---|---|---|
| `filecache.memorysize` | 64 MB | 512 MB |
| `filecache.chunksize` | 131072 | 524288 |
| `videoplayer.queuetimesize` | 40 (4 s) | 80 (8 s) |
| `videoplayer.queuedatasize` | 256 MB | 512 MB |
| `videoscreen.noofbuffers` | 2 | 3 |

Stop Kodi before you edit the file by hand.

`/storage/.kodi/userdata/advancedsettings.xml`

```xml
<advancedsettings version="1.0">
  <network>
    <curlclienttimeout>30</curlclienttimeout>
    <curllowspeedtime>30</curllowspeedtime>
    <curlretries>3</curlretries>
  </network>
  <gui>
    <algorithmdirtyregions>3</algorithmdirtyregions>
  </gui>
</advancedsettings>
```

## CPU, Ethernet and HDMI audio

`/storage/.config/autostart.sh`. The PCI address `0000:04:00.1` is the HDMI audio device on this box. Find yours with `lspci`.

```sh
#!/bin/sh
# Faster CPU clock response
echo 500 > /sys/devices/system/cpu/cpufreq/schedutil/rate_limit_us
# Ethernet power saving off, to avoid wake jitter (costs some power)
ethtool --set-eee eth0 eee off
# Keep HDMI audio awake (costs some power)
echo on > /sys/bus/pci/devices/0000:04:00.1/power/control
```

`/storage/.config/modprobe.d/99-kodi-audio-pm.conf`

```
options snd_hda_intel power_save=0 power_save_controller=N
```

## Weekly TRIM

`/storage/.config/system.d/fstrim-storage.service`

```ini
[Unit]
Description=Discard unused blocks on /storage NVMe

[Service]
Type=oneshot
Nice=19
IOSchedulingClass=idle
ExecStart=/usr/sbin/fstrim -v /storage
```

`/storage/.config/system.d/fstrim-storage.timer`

```ini
[Unit]
Description=Weekly fstrim on /storage NVMe

[Timer]
OnCalendar=Sun *-*-* 04:00:00
RandomizedDelaySec=15m
Persistent=true

[Install]
WantedBy=timers.target
```

Then run `systemctl enable --now fstrim-storage.timer`.

## Services turned off

Samba (`smbd`, `nmbd`, `wsdd2`), `rpcbind`, `connman-vpn`, `iwd` (Wi-Fi) and `pulseaudio`. Running services went from 19 to 12.

Turn off only what you do not use. Do not turn off Wi-Fi if it is your only connection to the box.
