# HackRF Toolbox

A no-admin Windows SDR toolbox for HackRF One.

The toolbox currently has two features:

- **ADS-B Aircraft Map** - live 1090 MHz ADS-B receive, decode, and aircraft plotting.
- **NOAA APT Planner** - legacy NOAA weather satellite pass planning, antenna guidance, and raw IQ capture support.

The app runs locally in a browser and is designed around the portable
`micromamba` environment already created in this workspace.

## Research Summary

### ADS-B

ADS-B aircraft messages are broadcast on 1090 MHz. This repo includes a local
decoder for DF17/DF18 messages and plots decoded aircraft positions on a
Leaflet/OpenStreetMap map.

### NOAA APT

Classic NOAA APT reception used NOAA-15, NOAA-18, and NOAA-19 around 137 MHz.
The ecosystem has several existing tools:

- **SatDump** - actively maintained satellite data processing software that can
  handle NOAA APT and many newer satellite formats.
- **noaa-apt** - open source NOAA APT decoder that turns recorded WAV files into
  images.
- **WXtoImg** - historically common, but abandoned/legacy.

Important 2026 status: NOAA APT is now a legacy workflow. NOAA-18 was
decommissioned on 2025-06-06, NOAA-19 on 2025-08-13, and NOAA-15 on
2025-08-19. The planner still calculates orbital passes for pointing practice
and capture experiments, but it cannot promise live NOAA APT imagery from
decommissioned satellites.

Useful references:

- SatDump NOAA/Meteor overview: https://usradioguy.com/satdump-for-meteor-noaa-decoding/
- noaa-apt decoder and guide: https://noaa-apt.mbernardi.com.ar/
- NOAA APT frequency guide: https://noaa-apt.mbernardi.com.ar/guide.html
- 137 MHz V-dipole guide: https://www.rtl-sdr.com/simple-noaameteor-weather-satellite-antenna-137-mhz-v-dipole/
- NOAA POES status: https://www.ospo.noaa.gov/operations/poes/status.html

## Requirements

- Windows
- HackRF One
- Python packages in the local `mamba-env`
- For ADS-B: 1090 MHz antenna, ideally near a window or outdoors
- For NOAA APT experiments: 137 MHz antenna and optional 137 MHz LNA/filter

This project avoids admin-only installation. HackRF tools and Python packages
are installed in the local `mamba-env` environment.

## Quick Start

From this directory:

```powershell
.\tools\Library\bin\micromamba.exe run -p .\mamba-env python .\adsb_gui.py
```

Then open:

```text
http://127.0.0.1:8765
```

Routes:

- `/` - toolbox feature picker
- `/adsb` - live ADS-B aircraft map
- `/noaa` - NOAA APT pass planner and capture tool

## ADS-B Feature

The ADS-B receiver powers an external LNA through the HackRF antenna port,
receives 1090 MHz IQ, decodes aircraft state in real time, and displays
aircraft on an OpenStreetMap map.

Default ADS-B settings:

```python
DEFAULT_CONFIG = {
    "sample_rate": 4_000_000,
    "frequency": 1_090_000_000,
    "bandwidth": 3_500_000,
    "lna_gain": 40,
    "vga_gain": 34,
    "amp": 0,
    "antenna_power": 1,
    "chunk_seconds": 1.0,
}
```

Important values:

- `antenna_power: 1` enables HackRF antenna port power for the external LNA.
- `amp: 0` keeps the HackRF internal RF amp off to reduce overload risk.
- `lna_gain` and `vga_gain` control HackRF receive gain.

When the receiver starts, the log should include:

```text
call hackrf_set_antenna_enable(1)
```

## NOAA APT Feature

The NOAA page provides:

- Pass prediction for NOAA-15, NOAA-18, and NOAA-19 from your latitude/longitude.
- Rise, peak, and set azimuth guidance.
- Frequency guidance:
  - NOAA-15: 137.6200 MHz
  - NOAA-18: 137.9125 MHz
  - NOAA-19: 137.1000 MHz
- 137 MHz V-dipole antenna guidance.
- Raw IQ capture controls with antenna power enabled.

The pass planner fetches TLEs from CelesTrak. NOAA satellites may be missing
from active weather groups, so the planner falls back to their NORAD catalog
IDs when available:

- NOAA-15: 25338
- NOAA-18: 28654
- NOAA-19: 33591

### Antenna Guidance

For a simple 137 MHz V-dipole:

- Each element: about `53 cm`
- Included angle: about `120 degrees`
- Tip spacing: about `90 cm`
- Mount horizontally with the open V aimed upward at clear sky.
- Prefer passes above `30 degrees` maximum elevation.

NOAA APT used RHCP. A fixed V-dipole is linearly polarized, so it is not
perfect, but it is a practical beginner antenna. A QFH, turnstile, or tracked
directional antenna can perform better.

### Capture Notes

The NOAA capture button records raw HackRF IQ under:

```text
captures/noaa/
```

The capture command uses:

```text
-p 1
```

to enable antenna/LNA power. The raw IQ capture is suitable for later DSP
experiments or conversion into decoder-specific input. For production NOAA-style
image decoding, SatDump or noaa-apt are better established tools.

## Offline ADS-B Decode

Captured signed 8-bit IQ files can be decoded with:

```powershell
.\tools\Library\bin\micromamba.exe run -p .\mamba-env python .\tools\decode_adsb_iq.py .\capture.iq --sample-rate 4000000 --debug
```

## Project Files

- `adsb_gui.py` - local web server, toolbox UI, ADS-B receiver, and API routes.
- `noaa_apt.py` - NOAA APT pass planner, antenna guidance, and capture helper.
- `tools/decode_adsb_iq.py` - reusable ADS-B IQ scanner and decoder.
- `README.md` - project setup and usage notes.
- `AGENTS.md` - maintenance notes for coding agents.

## Notes

The maps and TLE fetches need network access. Radio receive and decoding run
locally.

Large `.iq` captures, `captures/`, and local environment folders are intentionally
ignored by Git.
