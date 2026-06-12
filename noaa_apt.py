import json
import math
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from skyfield.api import EarthSatellite, load, wgs84


ROOT = Path(__file__).resolve().parent
MAMBA = ROOT / "tools" / "Library" / "bin" / "micromamba.exe"
ENV = ROOT / "mamba-env"
CAPTURE_DIR = ROOT / "captures" / "noaa"
TLE_URLS = [
    "https://celestrak.org/NORAD/elements/gp.php?GROUP=weather&FORMAT=tle",
    "https://celestrak.org/NORAD/elements/weather.txt",
]


SATELLITES = {
    "NOAA 15": {
        "norad_id": 25338,
        "frequency_hz": 137_620_000,
        "status": "decommissioned",
        "status_note": "NOAA-15 was decommissioned on 2025-08-19 UTC.",
    },
    "NOAA 18": {
        "norad_id": 28654,
        "frequency_hz": 137_912_500,
        "status": "decommissioned",
        "status_note": "NOAA-18 was decommissioned on 2025-06-06 UTC.",
    },
    "NOAA 19": {
        "norad_id": 33591,
        "frequency_hz": 137_100_000,
        "status": "decommissioned",
        "status_note": "NOAA-19 was decommissioned on 2025-08-13 UTC.",
    },
}


ANTENNA_GUIDANCE = {
    "band": "137 MHz VHF weather satellite band",
    "polarisation": "NOAA APT used RHCP; a fixed horizontal V-dipole is a simple practical compromise.",
    "v_dipole": {
        "element_length_cm": 53,
        "included_angle_deg": 120,
        "tip_spacing_cm": 90,
        "placement": "Mount horizontally with the open V aimed upward at clear sky, away from buildings and FM broadcast overload.",
    },
    "tracking": "For a fixed V-dipole, pick passes above 30 degrees maximum elevation. If using a handheld directional antenna, sweep along the pass azimuth and keep the antenna broadside to the satellite path.",
    "filtering": "A 137 MHz filter or NOAA-tuned LNA helps because FM broadcast and air-band signals can overload wideband SDR front ends.",
}


def fetch_tle_text(timeout=20):
    last_error = None
    for url in TLE_URLS:
        try:
            with urlopen(url, timeout=timeout) as response:
                return response.read().decode("utf-8", errors="replace")
        except URLError as exc:
            last_error = exc
    raise RuntimeError(f"Unable to fetch TLE data: {last_error}")


def parse_tles(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    satellites = {}
    i = 0
    while i + 2 < len(lines):
        name, line1, line2 = lines[i], lines[i + 1], lines[i + 2]
        if line1.startswith("1 ") and line2.startswith("2 "):
            normalized = name.upper().replace("-", " ")
            for wanted in SATELLITES:
                if normalized == wanted:
                    satellites[wanted] = (line1, line2)
            i += 3
        else:
            i += 1
    return satellites


def fetch_catalog_tle(norad_id, timeout=20):
    url = f"https://celestrak.org/NORAD/elements/gp.php?CATNR={norad_id}&FORMAT=tle"
    with urlopen(url, timeout=timeout) as response:
        parsed = parse_tles(response.read().decode("utf-8", errors="replace"))
    return parsed


def load_noaa_tles():
    try:
        tles = parse_tles(fetch_tle_text())
    except RuntimeError:
        tles = {}
    for name, meta in SATELLITES.items():
        if name in tles:
            continue
        try:
            tles.update(fetch_catalog_tle(meta["norad_id"]))
        except URLError:
            continue
    return tles


def bearing_hint(azimuth):
    directions = [
        "N",
        "NNE",
        "NE",
        "ENE",
        "E",
        "ESE",
        "SE",
        "SSE",
        "S",
        "SSW",
        "SW",
        "WSW",
        "W",
        "WNW",
        "NW",
        "NNW",
    ]
    return directions[int((azimuth + 11.25) // 22.5) % 16]


def format_time(dt):
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def plan_passes(lat, lon, hours=24, min_elevation=10):
    tles = load_noaa_tles()
    ts = load.timescale()
    observer = wgs84.latlon(lat, lon)
    start_dt = datetime.now(timezone.utc)
    end_dt = start_dt + timedelta(hours=hours)
    t0 = ts.from_datetime(start_dt)
    t1 = ts.from_datetime(end_dt)
    passes = []
    missing = []

    for name, meta in SATELLITES.items():
        tle = tles.get(name)
        if not tle:
            missing.append(name)
            continue
        satellite = EarthSatellite(tle[0], tle[1], name, ts)
        times, events = satellite.find_events(observer, t0, t1, altitude_degrees=min_elevation)
        for idx in range(0, len(events) - 2):
            if list(events[idx : idx + 3]) != [0, 1, 2]:
                continue
            rise_t, culminate_t, set_t = times[idx], times[idx + 1], times[idx + 2]
            rise_dt = rise_t.utc_datetime().replace(tzinfo=timezone.utc)
            max_dt = culminate_t.utc_datetime().replace(tzinfo=timezone.utc)
            set_dt = set_t.utc_datetime().replace(tzinfo=timezone.utc)
            difference = satellite - observer
            rise_alt, rise_az, _ = difference.at(rise_t).altaz()
            max_alt, max_az, _ = difference.at(culminate_t).altaz()
            set_alt, set_az, _ = difference.at(set_t).altaz()
            passes.append(
                {
                    "satellite": name,
                    "status": meta["status"],
                    "status_note": meta["status_note"],
                    "frequency_hz": meta["frequency_hz"],
                    "frequency_mhz": meta["frequency_hz"] / 1_000_000,
                    "rise_utc": format_time(rise_dt),
                    "max_utc": format_time(max_dt),
                    "set_utc": format_time(set_dt),
                    "duration_minutes": round((set_dt - rise_dt).total_seconds() / 60, 1),
                    "rise_az_deg": round(rise_az.degrees),
                    "max_az_deg": round(max_az.degrees),
                    "set_az_deg": round(set_az.degrees),
                    "rise_bearing": bearing_hint(rise_az.degrees),
                    "max_bearing": bearing_hint(max_az.degrees),
                    "set_bearing": bearing_hint(set_az.degrees),
                    "max_elevation_deg": round(max_alt.degrees, 1),
                    "recommended": bool(max_alt.degrees >= 30),
                }
            )
    passes.sort(key=lambda item: item["rise_utc"])
    return {
        "generated_utc": format_time(start_dt),
        "hours": hours,
        "min_elevation_deg": min_elevation,
        "location": {"lat": lat, "lon": lon},
        "missing_tles": missing,
        "antenna": ANTENNA_GUIDANCE,
        "passes": passes,
        "note": "NOAA APT is legacy: NOAA-15/18/19 are decommissioned, so passes are planning/pointing references rather than a promise of live APT imagery.",
    }


class NOAARecorder:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.last_capture = None

    def running(self):
        with self.lock:
            return self.process is not None and self.process.poll() is None

    def start_capture(self, satellite, seconds=900, gain=32, vga_gain=28, antenna_power=1):
        if satellite not in SATELLITES:
            raise ValueError(f"Unknown satellite: {satellite}")
        with self.lock:
            if self.running():
                raise RuntimeError("A NOAA capture is already running")
            CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            safe_name = satellite.lower().replace(" ", "_")
            path = CAPTURE_DIR / f"{stamp}_{safe_name}_apt.iq"
            cmd = [
                str(MAMBA),
                "run",
                "-p",
                str(ENV),
                "hackrf_transfer",
                "-r",
                str(path),
                "-f",
                str(SATELLITES[satellite]["frequency_hz"]),
                "-s",
                "2048000",
                "-b",
                "1750000",
                "-a",
                "0",
                "-p",
                str(antenna_power),
                "-l",
                str(gain),
                "-g",
                str(vga_gain),
                "-n",
                str(int(2_048_000 * seconds)),
            ]
            self.process = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self.last_capture = {
                "path": str(path),
                "satellite": satellite,
                "seconds": seconds,
                "frequency_hz": SATELLITES[satellite]["frequency_hz"],
                "started_utc": format_time(datetime.now(timezone.utc)),
                "command": " ".join(cmd),
            }
            return dict(self.last_capture)

    def stop(self):
        with self.lock:
            if self.process and self.process.poll() is None:
                self.process.terminate()

    def status(self):
        with self.lock:
            running = self.running()
            return {"running": running, "last_capture": self.last_capture}


recorder = NOAARecorder()


def noaa_status():
    return {
        "satellites": SATELLITES,
        "antenna": ANTENNA_GUIDANCE,
        "recorder": recorder.status(),
    }
