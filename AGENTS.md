# Agent Notes

## Scope

This repository contains a local HackRF ADS-B receiver and browser GUI. Keep
changes focused on the receiver, decoder, UI, and documentation unless the user
asks for broader repo maintenance.

## Runtime

Use the local environment:

```powershell
.\tools\Library\bin\micromamba.exe run -p .\mamba-env python .\adsb_gui.py
```

The app serves the UI at:

```text
http://127.0.0.1:8765
```

## Hardware Assumptions

- HackRF One is connected over USB.
- An external LNA may be connected.
- The receiver must enable HackRF antenna port power with `-p 1` before live
  ADS-B capture when the external LNA is used.
- The HackRF internal amp is intentionally disabled by default with `-a 0`.

Do not remove `antenna_power: 1` or the `-p 1` receiver argument unless the user
explicitly asks to run without LNA/bias power.

## Validation

Run syntax checks after Python edits:

```powershell
.\tools\Library\bin\micromamba.exe run -p .\mamba-env python -m py_compile .\adsb_gui.py .\tools\decode_adsb_iq.py
```

For offline decoder checks, use an existing IQ capture if present:

```powershell
.\tools\Library\bin\micromamba.exe run -p .\mamba-env python .\tools\decode_adsb_iq.py .\adsb_1090_4msps_lna_bias_60s.iq --sample-rate 4000000 --debug
```

Large IQ captures are not source files. Avoid committing files matching
`*.iq`.

## UI

The UI is embedded in `adsb_gui.py` and uses Leaflet with OpenStreetMap tiles.
It should remain a practical receiver dashboard, not a marketing page.

Keep controls compact and operational:

- Start/Stop receiver controls.
- Aircraft list with ICAO, callsign, altitude, speed, track, and message count.
- Map markers for aircraft with decoded positions.
- Live receiver log for HackRF startup and stream health.

## Safety

This project is receive-only. Do not add transmit features or sample playback
without explicit user approval.
