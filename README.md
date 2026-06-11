# HackRF ADS-B Live

A small no-admin Windows ADS-B receiver and map UI for HackRF One.

The app powers an external LNA through the HackRF antenna port, receives
1090 MHz ADS-B messages, decodes aircraft state in real time, and displays
aircraft on an OpenStreetMap/Leaflet map in a local browser UI.

## Features

- Detects and uses HackRF One from user space.
- Enables external LNA/bias power with `hackrf_transfer -p 1`.
- Streams live IQ samples from `hackrf_transfer`.
- Decodes CRC-valid ADS-B DF17/DF18 messages.
- Recovers some one-bit errored Mode S frames.
- Decodes callsign, airborne position, altitude, ground speed, and track.
- Shows aircraft on a Leaflet map using OpenStreetMap tiles.
- Provides Start/Stop controls and a live receiver log.

## Requirements

- Windows
- HackRF One
- External 1090 MHz antenna, ideally near a window or outdoors
- Optional external LNA powered from the HackRF antenna port
- Python and HackRF tools installed in the local `mamba-env` environment

This project is designed to avoid admin-only installation. The current local
setup uses portable `micromamba` in `tools/` and a local environment in
`mamba-env/`.

## Quick Start

From this directory:

```powershell
.\tools\Library\bin\micromamba.exe run -p .\mamba-env python .\adsb_gui.py
```

Then open:

```text
http://127.0.0.1:8765
```

The web page starts the receiver automatically. You can also use the Start and
Stop buttons in the sidebar.

## Receiver Settings

The default live receiver settings are in `adsb_gui.py`:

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

That confirms LNA/bias power is enabled.

## Offline Decode

Captured signed 8-bit IQ files can be decoded with:

```powershell
.\tools\Library\bin\micromamba.exe run -p .\mamba-env python .\tools\decode_adsb_iq.py .\capture.iq --sample-rate 4000000 --debug
```

The decoder prints valid DF17/DF18 ADS-B frames and a summary of aircraft ICAO
addresses seen in the capture.

## Project Files

- `adsb_gui.py` - local web server, HackRF live receiver, ADS-B state store, and map UI.
- `tools/decode_adsb_iq.py` - reusable ADS-B IQ scanner and decoder.
- `README.md` - project setup and usage notes.
- `AGENTS.md` - maintenance notes for coding agents.

## Notes

The map uses OpenStreetMap tiles through Leaflet, so the browser needs network
access to load the map background. The receiver and decoder run locally.

Large `.iq` capture files are useful for testing but should usually not be
committed to Git.
