"""Load- and DV-aware AMD GPU clock, MCLK, and SMU10 power profile service."""
import glob
import os
import re
import time

import xbmc

POLL_SECONDS = 1
LIGHT_MIN_MHZ = 400
HEAVY_MIN_MHZ = 700
HEAVY_BUSY_TRIGGER = 30
HEAVY_HOLD_SECONDS = 30
POWER_PROFILE_COMPUTE = "5"
POWER_PROFILE_DEFAULT = "0"


def log(message, level=xbmc.LOGINFO):
    xbmc.log("service.cb1.gpuclock: " + message, level)


def find_control():
    for path in glob.glob("/sys/class/drm/card*/device/power_dpm_force_performance_level"):
        vendor_path = os.path.join(os.path.dirname(path), "vendor")
        try:
            if read(vendor_path).strip() == "0x1002":
                return path
        except OSError:
            continue
    return None


def read(path):
    with open(path) as f:
        return f.read()


def write(path, value):
    with open(path, "w") as f:
        f.write(value)


def dev_file(ctrl_path, name):
    return os.path.join(os.path.dirname(ctrl_path), name)


def current_minimum(ctrl_path):
    match = re.search(r"OD_SCLK:\s*0:\s*(\d+)", read(dev_file(ctrl_path, "pp_od_clk_voltage")), re.I)
    return int(match.group(1)) if match else None


def read_gpu_busy(ctrl_path):
    try:
        return int(read(dev_file(ctrl_path, "gpu_busy_percent")).strip())
    except (OSError, ValueError):
        return 0


def mclk_indices(ctrl_path):
    indices = []
    try:
        for line in read(dev_file(ctrl_path, "pp_dpm_mclk")).splitlines():
            match = re.match(r"\s*(\d+)\s*:", line)
            if match:
                indices.append(int(match.group(1)))
    except OSError:
        return []
    return sorted(indices)


def active_power_profile(ctrl_path):
    try:
        for line in read(dev_file(ctrl_path, "pp_power_profile_mode")).splitlines():
            if "*" in line:
                match = re.match(r"\s*(\d+)\b", line)
                if match:
                    return match.group(1)
    except OSError:
        pass
    return None


class ClockController:
    def __init__(self, ctrl_path):
        self.ctrl_path = ctrl_path
        self.heavy_until = 0.0
        self.profile_supported = True
        self.mclk_supported = True
        self.last_tier = None
        self.last_profile_target = None
        self.last_mclk_target = None

    def is_heavy_playback(self, now):
        hdr = (xbmc.getInfoLabel("VideoPlayer.HdrType") or "").lower()
        if "dolby" in hdr or hdr == "dv":
            self.heavy_until = max(self.heavy_until, now + HEAVY_HOLD_SECONDS)
            return True
        if read_gpu_busy(self.ctrl_path) >= HEAVY_BUSY_TRIGGER:
            self.heavy_until = now + HEAVY_HOLD_SECONDS
        return now < self.heavy_until

    def _set_profile(self, target):
        if not self.profile_supported or self.last_profile_target == target:
            return
        if active_power_profile(self.ctrl_path) == target:
            self.last_profile_target = target
            return
        try:
            write(dev_file(self.ctrl_path, "pp_power_profile_mode"), target)
            self.last_profile_target = target
            log("power profile set to %s" % target)
        except OSError as error:
            self.profile_supported = False
            log("power profile mode unsupported (%s); disabling profile control" % error, xbmc.LOGWARNING)

    def _set_mclk(self, target):
        if not self.mclk_supported or not target or self.last_mclk_target == target:
            return
        try:
            write(dev_file(self.ctrl_path, "pp_dpm_mclk"), target)
            self.last_mclk_target = target
            log("MCLK levels set to %s" % target)
        except OSError as error:
            self.mclk_supported = False
            log("MCLK control unsupported (%s); disabling MCLK control" % error, xbmc.LOGWARNING)

    def apply_playing(self, heavy):
        tier = "heavy" if heavy else "light"
        min_mhz = HEAVY_MIN_MHZ if heavy else LIGHT_MIN_MHZ
        indices = mclk_indices(self.ctrl_path)
        if indices:
            if heavy:
                mclk_target = str(indices[-1])
            elif len(indices) >= 2:
                mclk_target = " ".join(str(i) for i in indices[-2:])
            else:
                mclk_target = str(indices[-1])
        else:
            mclk_target = None

        level = read(self.ctrl_path).strip()
        if level == "high":
            return  # fallback already in use
        if level != "manual":
            write(self.ctrl_path, "manual")
            self.last_profile_target = None
            self.last_mclk_target = None

        try:
            if current_minimum(self.ctrl_path) != min_mhz:
                od_path = dev_file(self.ctrl_path, "pp_od_clk_voltage")
                write(od_path, "s 0 %d" % min_mhz)
                write(od_path, "c")
                if current_minimum(self.ctrl_path) != min_mhz:
                    raise OSError("driver did not keep the new minimum")
                log("GPU minimum set to %d MHz (%s)" % (min_mhz, tier))
        except OSError as error:
            log("minimum clock failed (%s); using full clock" % error, xbmc.LOGWARNING)
            write(self.ctrl_path, "high")
            self.last_tier = "high"
            return

        self._set_profile(POWER_PROFILE_COMPUTE)
        self._set_mclk(mclk_target)
        self.last_tier = tier

    def apply_idle(self):
        level = read(self.ctrl_path).strip()
        if level != "auto":
            if level == "manual":
                if self.profile_supported:
                    try:
                        write(dev_file(self.ctrl_path, "pp_power_profile_mode"), POWER_PROFILE_DEFAULT)
                    except OSError as error:
                        log("could not restore power profile: %s" % error, xbmc.LOGWARNING)
                indices = mclk_indices(self.ctrl_path)
                if self.mclk_supported and indices:
                    try:
                        write(dev_file(self.ctrl_path, "pp_dpm_mclk"), " ".join(str(i) for i in indices))
                    except OSError as error:
                        log("could not restore MCLK levels: %s" % error, xbmc.LOGWARNING)
                try:
                    od_path = dev_file(self.ctrl_path, "pp_od_clk_voltage")
                    write(od_path, "r")
                    write(od_path, "c")
                except OSError as error:
                    log("could not reset the clock range: %s" % error, xbmc.LOGWARNING)
            write(self.ctrl_path, "auto")
            log("GPU clock set to auto")
        self.heavy_until = 0.0
        self.last_tier = None
        self.last_profile_target = None
        self.last_mclk_target = None


def main():
    path = find_control()
    if not path:
        log("no AMD GPU clock control found; exiting", xbmc.LOGWARNING)
        return
    controller = ClockController(path)
    monitor = xbmc.Monitor()
    player = xbmc.Player()
    failed = False
    log("started v2.0.0")
    try:
        while not monitor.abortRequested():
            playing = player.isPlayingVideo() and not xbmc.getCondVisibility("Player.Paused")
            try:
                if playing:
                    heavy = controller.is_heavy_playback(time.monotonic())
                    controller.apply_playing(heavy)
                else:
                    controller.apply_idle()
                failed = False
            except OSError as error:
                if not failed:
                    log("could not set GPU clock: %s" % error, xbmc.LOGERROR)
                failed = True
            if monitor.waitForAbort(POLL_SECONDS):
                break
    finally:
        try:
            controller.apply_idle()
        except OSError as error:
            log("could not restore GPU clock on stop: %s" % error, xbmc.LOGWARNING)
        log("stopped")


main()
