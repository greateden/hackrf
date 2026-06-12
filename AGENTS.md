# Agent Notes

## Scope

This repository is a HackRF One toolbox. Current features:

- ADS-B live receiver and aircraft map.
- NOAA APT legacy pass planner and capture helper.

Keep changes focused on receiver tools, decoders/planners, UI, and docs unless
the user asks for broader repo maintenance.

## Runtime

Use the local environment:

```powershell
.\tools\Library\bin\micromamba.exe run -p .\mamba-env python .\adsb_gui.py
```

The app serves:

```text
http://127.0.0.1:8765
```

Routes:

- `/` toolbox launcher
- `/adsb` ADS-B aircraft map
- `/noaa` NOAA APT planner/capture page

## Hardware Assumptions

- HackRF One is connected over USB.
- An external LNA may be connected.
- ADS-B live receive must enable HackRF antenna port power with `-p 1` when the
  external LNA is used.
- NOAA capture also uses `-p 1` by default for LNA/bias power.
- The HackRF internal amp is intentionally disabled by default with `-a 0`.

Do not remove `antenna_power: 1` or the `-p 1` receiver/capture arguments unless
the user explicitly asks to run without LNA/bias power.

## NOAA APT Reality Check

As of 2026, NOAA APT is legacy:

- NOAA-18 decommissioned on 2025-06-06.
- NOAA-19 decommissioned on 2025-08-13.
- NOAA-15 decommissioned on 2025-08-19.

Keep the UI honest about this. The NOAA tool should be described as pass
planning, pointing guidance, and raw IQ capture for legacy/experimental
workflows, not as a guaranteed live image fetcher.

For real image decoding, mention established tools such as SatDump and noaa-apt
instead of pretending the local raw IQ capture is a complete production decoder.

## Validation

Run syntax checks after Python edits:

```powershell
.\tools\Library\bin\micromamba.exe run -p .\mamba-env python -m py_compile .\adsb_gui.py .\noaa_apt.py .\tools\decode_adsb_iq.py
```

Check NOAA pass planning:

```powershell
.\tools\Library\bin\micromamba.exe run -p .\mamba-env python -c "import noaa_apt; print(len(noaa_apt.plan_passes(-45.8742, 170.5036, hours=12)['passes']))"
```

For offline ADS-B decoder checks, use an existing IQ capture if present:

```powershell
.\tools\Library\bin\micromamba.exe run -p .\mamba-env python .\tools\decode_adsb_iq.py .\adsb_1090_4msps_lna_bias_60s.iq --sample-rate 4000000 --debug
```

Large IQ captures are not source files. Avoid committing files matching `*.iq`,
`*.wav`, or anything under `captures/`.

## UI

The UI is embedded in `adsb_gui.py` and should remain a practical toolbox, not a
landing page.

Keep controls compact and operational:

- ADS-B: Start/Stop receiver, aircraft list, map markers, receiver log.
- NOAA: latitude/longitude inputs, pass table, antenna dimensions, status notes,
  and capture controls.

## Safety

This project is receive-only. Do not add transmit features or sample playback
without explicit user approval.
