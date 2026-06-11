import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
from decode_adsb_iq import bits_to_int, decode_callsign, hex_from_bits, scan_raw


ROOT = Path(__file__).resolve().parent
MAMBA = ROOT / "tools" / "Library" / "bin" / "micromamba.exe"
ENV = ROOT / "mamba-env"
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


HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>HackRF ADS-B Live</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <style>
    :root {
      color-scheme: dark;
      --bg: #101214;
      --panel: #191d20;
      --panel-2: #22272b;
      --line: #343b40;
      --text: #f2f4f3;
      --muted: #aeb7b4;
      --accent: #42d392;
      --warn: #ffb454;
      --bad: #ff6b6b;
      --map-filter: saturate(0.85) brightness(0.82);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Segoe UI", Roboto, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      overflow: hidden;
    }
    .app {
      display: grid;
      grid-template-columns: minmax(320px, 380px) 1fr;
      height: 100vh;
      min-height: 620px;
    }
    aside {
      border-right: 1px solid var(--line);
      background: var(--panel);
      display: flex;
      flex-direction: column;
      min-width: 0;
    }
    header {
      padding: 18px 18px 14px;
      border-bottom: 1px solid var(--line);
    }
    h1 {
      margin: 0;
      font-size: 22px;
      font-weight: 700;
      letter-spacing: 0;
    }
    .subtitle {
      margin-top: 4px;
      color: var(--muted);
      font-size: 13px;
    }
    .status-row {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
      padding: 14px 14px 10px;
      border-bottom: 1px solid var(--line);
    }
    .metric {
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 10px;
      min-width: 0;
    }
    .metric .value {
      font-size: 19px;
      font-weight: 700;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .metric .label {
      color: var(--muted);
      font-size: 11px;
      margin-top: 3px;
      text-transform: uppercase;
    }
    .controls {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      padding: 0 14px 14px;
      border-bottom: 1px solid var(--line);
    }
    button {
      border: 1px solid var(--line);
      border-radius: 8px;
      color: var(--text);
      background: var(--panel-2);
      padding: 10px 12px;
      font-weight: 650;
      cursor: pointer;
    }
    button.primary { background: #1d6f4f; border-color: #2f9b71; }
    button.danger { background: #633033; border-color: #9f4d52; }
    button:hover { filter: brightness(1.12); }
    section {
      padding: 14px;
      overflow: auto;
    }
    h2 {
      font-size: 13px;
      color: var(--muted);
      margin: 2px 0 10px;
      font-weight: 700;
      text-transform: uppercase;
    }
    .aircraft-list {
      display: grid;
      gap: 8px;
    }
    .aircraft {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel-2);
      padding: 10px;
    }
    .aircraft-top {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: baseline;
    }
    .icao { font-weight: 800; font-size: 15px; }
    .seen { color: var(--muted); font-size: 12px; white-space: nowrap; }
    .details {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 6px 10px;
      margin-top: 8px;
      color: var(--muted);
      font-size: 12px;
    }
    .details strong { color: var(--text); font-weight: 650; }
    #map {
      height: 100vh;
      width: 100%;
      background: #1a1f20;
    }
    .leaflet-tile { filter: var(--map-filter); }
    .plane-marker {
      width: 30px;
      height: 30px;
      display: grid;
      place-items: center;
      color: #111;
      background: var(--accent);
      border: 2px solid #e8fff5;
      border-radius: 50%;
      font-weight: 900;
      box-shadow: 0 2px 12px rgba(0,0,0,0.45);
      transform-origin: center;
    }
    .log {
      margin-top: 14px;
      border-top: 1px solid var(--line);
      padding-top: 12px;
      font-family: Consolas, monospace;
      font-size: 11px;
      color: var(--muted);
      max-height: 180px;
      overflow: auto;
      white-space: pre-wrap;
    }
    .banner {
      position: absolute;
      top: 12px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 1000;
      padding: 8px 12px;
      border-radius: 8px;
      background: rgba(25, 29, 32, 0.92);
      border: 1px solid var(--line);
      color: var(--muted);
      font-size: 12px;
    }
    @media (max-width: 820px) {
      body { overflow: auto; }
      .app { grid-template-columns: 1fr; height: auto; min-height: 100vh; }
      aside { height: 45vh; min-height: 360px; border-right: 0; border-bottom: 1px solid var(--line); }
      #map { height: 55vh; min-height: 420px; }
    }
  </style>
</head>
<body>
  <div class="app">
    <aside>
      <header>
        <h1>HackRF ADS-B Live</h1>
        <div class="subtitle" id="receiver">Receiver idle</div>
      </header>
      <div class="status-row">
        <div class="metric"><div class="value" id="aircraft-count">0</div><div class="label">Aircraft</div></div>
        <div class="metric"><div class="value" id="message-count">0</div><div class="label">Messages</div></div>
        <div class="metric"><div class="value" id="position-count">0</div><div class="label">Positions</div></div>
      </div>
      <div class="controls">
        <button class="primary" id="start">Start</button>
        <button class="danger" id="stop">Stop</button>
      </div>
      <section>
        <h2>Aircraft</h2>
        <div class="aircraft-list" id="aircraft"></div>
        <div class="log" id="log"></div>
      </section>
    </aside>
    <main>
      <div class="banner" id="banner">Waiting for live ADS-B messages</div>
      <div id="map"></div>
    </main>
  </div>
  <script>
    const map = L.map('map', { zoomControl: true }).setView([-41.2, 174.8], 6);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: '&copy; OpenStreetMap contributors'
    }).addTo(map);

    const markers = new Map();
    let fitted = false;

    function planeIcon(track) {
      const rotation = Number.isFinite(track) ? `rotate(${track}deg)` : '';
      return L.divIcon({
        className: '',
        html: `<div class="plane-marker" style="transform:${rotation}">⌃</div>`,
        iconSize: [30, 30],
        iconAnchor: [15, 15],
      });
    }

    function fmt(value, suffix = '') {
      if (value === null || value === undefined || value === '') return '—';
      return `${value}${suffix}`;
    }

    function age(seconds) {
      if (!Number.isFinite(seconds)) return '—';
      if (seconds < 2) return 'now';
      if (seconds < 60) return `${Math.round(seconds)}s`;
      return `${Math.round(seconds / 60)}m`;
    }

    function update(data) {
      document.getElementById('receiver').textContent = data.running
        ? `Receiving 1090 MHz · LNA power ${data.config.antenna_power ? 'on' : 'off'}`
        : 'Receiver idle';
      document.getElementById('aircraft-count').textContent = data.aircraft.length;
      document.getElementById('message-count').textContent = data.message_count;
      document.getElementById('position-count').textContent = data.position_count;
      document.getElementById('banner').textContent = data.running
        ? 'Live receiver running'
        : 'Receiver stopped';

      const list = document.getElementById('aircraft');
      list.innerHTML = '';
      const bounds = [];
      data.aircraft.forEach(ac => {
        const item = document.createElement('div');
        item.className = 'aircraft';
        item.innerHTML = `
          <div class="aircraft-top">
            <div><span class="icao">${ac.icao}</span> ${ac.callsign ? `<span>${ac.callsign}</span>` : ''}</div>
            <div class="seen">${age(ac.age_seconds)}</div>
          </div>
          <div class="details">
            <div>Altitude <strong>${fmt(ac.altitude_ft, ' ft')}</strong></div>
            <div>Speed <strong>${fmt(ac.speed_kt, ' kt')}</strong></div>
            <div>Track <strong>${fmt(ac.track_deg, '°')}</strong></div>
            <div>Frames <strong>${ac.messages}</strong></div>
          </div>`;
        list.appendChild(item);

        if (Number.isFinite(ac.lat) && Number.isFinite(ac.lon)) {
          const pos = [ac.lat, ac.lon];
          bounds.push(pos);
          const popup = `<strong>${ac.callsign || ac.icao}</strong><br>${ac.icao}<br>${fmt(ac.altitude_ft, ' ft')} · ${fmt(ac.speed_kt, ' kt')}`;
          if (!markers.has(ac.icao)) {
            markers.set(ac.icao, L.marker(pos, { icon: planeIcon(ac.track_deg) }).addTo(map).bindPopup(popup));
          } else {
            markers.get(ac.icao).setLatLng(pos).setIcon(planeIcon(ac.track_deg)).setPopupContent(popup);
          }
        }
      });

      for (const [icao, marker] of markers.entries()) {
        if (!data.aircraft.find(ac => ac.icao === icao && Number.isFinite(ac.lat))) {
          map.removeLayer(marker);
          markers.delete(icao);
        }
      }
      if (!fitted && bounds.length) {
        map.fitBounds(bounds, { maxZoom: 9, padding: [40, 40] });
        fitted = true;
      }

      const log = document.getElementById('log');
      log.textContent = data.log.slice(-8).join('\n');
    }

    async function command(path) {
      await fetch(path, { method: 'POST' });
    }

    document.getElementById('start').addEventListener('click', () => command('/api/start'));
    document.getElementById('stop').addEventListener('click', () => command('/api/stop'));

    const events = new EventSource('/events');
    events.onmessage = event => update(JSON.parse(event.data));
    fetch('/api/start', { method: 'POST' });
  </script>
</body>
</html>"""


def bits_from_hex(message):
    bits = []
    for char in message:
        bits.extend(int(bit) for bit in f"{int(char, 16):04b}")
    return bits


def cpr_nl(lat):
    lat = abs(lat)
    if lat < 10.47047130:
        return 59
    if lat < 14.82817437:
        return 58
    if lat < 18.18626357:
        return 57
    if lat < 21.02939493:
        return 56
    if lat < 23.54504487:
        return 55
    if lat < 25.82924707:
        return 54
    if lat < 27.93898710:
        return 53
    if lat < 29.91135686:
        return 52
    if lat < 31.77209708:
        return 51
    if lat < 33.53993436:
        return 50
    if lat < 35.22899598:
        return 49
    if lat < 36.85025108:
        return 48
    if lat < 38.41241892:
        return 47
    if lat < 39.92256684:
        return 46
    if lat < 41.38651832:
        return 45
    if lat < 42.80914012:
        return 44
    if lat < 44.19454951:
        return 43
    if lat < 45.54626723:
        return 42
    if lat < 46.86733252:
        return 41
    if lat < 48.16039128:
        return 40
    if lat < 49.42776439:
        return 39
    if lat < 50.67150166:
        return 38
    if lat < 51.89342469:
        return 37
    if lat < 53.09516153:
        return 36
    if lat < 54.27817472:
        return 35
    if lat < 55.44378444:
        return 34
    if lat < 56.59318756:
        return 33
    if lat < 57.72747354:
        return 32
    if lat < 58.84763776:
        return 31
    if lat < 59.95459277:
        return 30
    if lat < 61.04917774:
        return 29
    if lat < 62.13216659:
        return 28
    if lat < 63.20427479:
        return 27
    if lat < 64.26616523:
        return 26
    if lat < 65.31845310:
        return 25
    if lat < 66.36171008:
        return 24
    if lat < 67.39646774:
        return 23
    if lat < 68.42322022:
        return 22
    if lat < 69.44242631:
        return 21
    if lat < 70.45451075:
        return 20
    if lat < 71.45986473:
        return 19
    if lat < 72.45884545:
        return 18
    if lat < 73.45177442:
        return 17
    if lat < 74.43893416:
        return 16
    if lat < 75.42056257:
        return 15
    if lat < 76.39684391:
        return 14
    if lat < 77.36789461:
        return 13
    if lat < 78.33374083:
        return 12
    if lat < 79.29428225:
        return 11
    if lat < 80.24923213:
        return 10
    if lat < 81.19801349:
        return 9
    if lat < 82.13956981:
        return 8
    if lat < 83.07199445:
        return 7
    if lat < 83.99173563:
        return 6
    if lat < 84.89166191:
        return 5
    if lat < 85.75541621:
        return 4
    if lat < 86.53536998:
        return 3
    if lat < 87.00000000:
        return 2
    return 1


def decode_airborne_altitude(me):
    ac = me[8:20]
    if ac[4] != 1:
        return None
    value = bits_to_int(ac[:4] + ac[5:])
    return value * 25 - 1000


def decode_velocity(me):
    subtype = bits_to_int(me[5:8])
    if subtype not in (1, 2):
        return None, None
    ew_sign = me[13]
    ew_velocity = bits_to_int(me[14:24]) - 1
    ns_sign = me[24]
    ns_velocity = bits_to_int(me[25:35]) - 1
    if ew_velocity < 0 or ns_velocity < 0:
        return None, None
    east = -ew_velocity if ew_sign else ew_velocity
    north = -ns_velocity if ns_sign else ns_velocity
    speed = math.hypot(east, north)
    track = (math.degrees(math.atan2(east, north)) + 360) % 360
    if subtype == 2:
        speed *= 4
    return round(speed), round(track)


def decode_position(even, odd, use_odd):
    lat_even = even["lat"] / 131072.0
    lon_even = even["lon"] / 131072.0
    lat_odd = odd["lat"] / 131072.0
    lon_odd = odd["lon"] / 131072.0
    j = math.floor(59 * lat_even - 60 * lat_odd + 0.5)
    rlat_even = 6.0 * ((j % 60) + lat_even)
    rlat_odd = (360.0 / 59.0) * ((j % 59) + lat_odd)
    if rlat_even >= 270:
        rlat_even -= 360
    if rlat_odd >= 270:
        rlat_odd -= 360
    if cpr_nl(rlat_even) != cpr_nl(rlat_odd):
        return None
    frame = odd if use_odd else even
    lat = rlat_odd if use_odd else rlat_even
    ni = max(cpr_nl(lat) - (1 if use_odd else 0), 1)
    dlon = 360.0 / ni
    m = math.floor(lon_even * (cpr_nl(lat) - 1) - lon_odd * cpr_nl(lat) + 0.5)
    lon = dlon * ((m % ni) + frame["lon"] / 131072.0)
    if lon > 180:
        lon -= 360
    return round(lat, 6), round(lon, 6)


class AircraftStore:
    def __init__(self):
        self.lock = threading.Lock()
        self.aircraft = {}
        self.message_count = 0
        self.position_count = 0
        self.log = []
        self.seen_messages = {}

    def add_log(self, line):
        with self.lock:
            self.log.append(line)
            self.log = self.log[-80:]

    def handle_message(self, message, confidence, corrected_at):
        now = time.time()
        with self.lock:
            if message in self.seen_messages and now - self.seen_messages[message] < 30:
                return
            self.seen_messages[message] = now
            self.message_count += 1
        bits = bits_from_hex(message)
        df = bits_to_int(bits[:5])
        if df not in (17, 18):
            return
        icao = f"{bits_to_int(bits[8:32]):06X}"
        me = bits[32:88]
        tc = bits_to_int(me[:5])
        update = {
            "icao": icao,
            "last_seen": now,
            "last_message": message,
            "confidence": round(confidence, 2),
            "corrected": corrected_at is not None,
        }
        if 1 <= tc <= 4:
            callsign = decode_callsign(me)
            if callsign:
                update["callsign"] = callsign
        if 9 <= tc <= 18:
            update["altitude_ft"] = decode_airborne_altitude(me)
            frame = {
                "time": now,
                "format": me[21],
                "lat": bits_to_int(me[22:39]),
                "lon": bits_to_int(me[39:56]),
            }
            update["cpr_odd" if frame["format"] else "cpr_even"] = frame
        if tc == 19:
            speed, track = decode_velocity(me)
            update["speed_kt"] = speed
            update["track_deg"] = track

        with self.lock:
            ac = self.aircraft.setdefault(icao, {"icao": icao, "messages": 0})
            ac["messages"] += 1
            ac.update({k: v for k, v in update.items() if v is not None})
            even = ac.get("cpr_even")
            odd = ac.get("cpr_odd")
            if even and odd and abs(even["time"] - odd["time"]) <= 10:
                pos = decode_position(even, odd, odd["time"] > even["time"])
                if pos:
                    ac["lat"], ac["lon"] = pos
                    ac["position_time"] = now
                    self.position_count += 1
            self.log.append(f"{time.strftime('%H:%M:%S')} {icao} TC{tc} {message}")
            self.log = self.log[-80:]

    def snapshot(self, running, config):
        now = time.time()
        with self.lock:
            aircraft = []
            for ac in self.aircraft.values():
                age = now - ac.get("last_seen", now)
                if age > 180:
                    continue
                aircraft.append(
                    {
                        "icao": ac["icao"],
                        "callsign": ac.get("callsign"),
                        "lat": ac.get("lat"),
                        "lon": ac.get("lon"),
                        "altitude_ft": ac.get("altitude_ft"),
                        "speed_kt": ac.get("speed_kt"),
                        "track_deg": ac.get("track_deg"),
                        "messages": ac.get("messages", 0),
                        "age_seconds": round(age, 1),
                    }
                )
            aircraft.sort(key=lambda item: item["age_seconds"])
            return {
                "running": running,
                "config": config,
                "aircraft": aircraft,
                "message_count": self.message_count,
                "position_count": self.position_count,
                "log": list(self.log),
            }


class Receiver:
    def __init__(self, store):
        self.store = store
        self.config = dict(DEFAULT_CONFIG)
        self.process = None
        self.thread = None
        self.stderr_thread = None
        self.stop_event = threading.Event()
        self.lock = threading.Lock()

    def running(self):
        with self.lock:
            return self.thread is not None and self.thread.is_alive()

    def start(self):
        if self.running():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run, name="hackrf-receiver", daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        with self.lock:
            process = self.process
        if process and process.poll() is None:
            process.terminate()

    def _stderr_reader(self, process):
        for line in iter(process.stderr.readline, b""):
            text = line.decode("utf-8", errors="replace").strip()
            if text:
                self.store.add_log(text)

    def _run(self):
        cfg = self.config
        cmd = [
            str(MAMBA),
            "run",
            "-p",
            str(ENV),
            "hackrf_transfer",
            "-r",
            "-",
            "-f",
            str(cfg["frequency"]),
            "-s",
            str(cfg["sample_rate"]),
            "-b",
            str(cfg["bandwidth"]),
            "-a",
            str(cfg["amp"]),
            "-p",
            str(cfg["antenna_power"]),
            "-l",
            str(cfg["lna_gain"]),
            "-g",
            str(cfg["vga_gain"]),
        ]
        self.store.add_log("Starting HackRF with antenna power enabled (-p 1)")
        try:
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(ROOT))
        except OSError as exc:
            self.store.add_log(f"Failed to start HackRF: {exc}")
            return
        with self.lock:
            self.process = process
        self.stderr_thread = threading.Thread(target=self._stderr_reader, args=(process,), daemon=True)
        self.stderr_thread.start()
        chunk_bytes = int(cfg["sample_rate"] * 2 * cfg["chunk_seconds"])
        overlap = int(cfg["sample_rate"] * 2 * 0.002)
        sample_queue = queue.Queue(maxsize=8)

        def decode_worker():
            carry = b""
            while not self.stop_event.is_set():
                try:
                    block = sample_queue.get(timeout=0.5)
                except queue.Empty:
                    if process.poll() is not None:
                        break
                    continue
                if block is None:
                    break
                data = carry + block
                if len(data) % 2:
                    data = data[:-1]
                raw = np.frombuffer(data, dtype=np.int8)
                try:
                    for _, confidence, corrected_at, message, _ in scan_raw(raw, cfg["sample_rate"], max_frames=200):
                        self.store.handle_message(message, confidence, corrected_at)
                except Exception as exc:
                    self.store.add_log(f"Decode error: {exc}")
                carry = data[-overlap:]

        worker = threading.Thread(target=decode_worker, name="adsb-decoder", daemon=True)
        worker.start()
        while not self.stop_event.is_set():
            block = process.stdout.read(chunk_bytes)
            if not block:
                break
            try:
                sample_queue.put(block, timeout=0.1)
            except queue.Full:
                try:
                    sample_queue.get_nowait()
                except queue.Empty:
                    pass
                self.store.add_log("Decoder backlog: dropped one IQ block")
                sample_queue.put(block)
        try:
            sample_queue.put_nowait(None)
        except queue.Full:
            pass
        worker.join(timeout=2)
        if process.poll() is None:
            process.terminate()
        with self.lock:
            self.process = None
        self.store.add_log("Receiver stopped")


store = AircraftStore()
receiver = Receiver(store)


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body, content_type="text/plain; charset=utf-8"):
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            self._send(200, HTML, "text/html; charset=utf-8")
            return
        if path == "/api/status":
            self._send(200, json.dumps(store.snapshot(receiver.running(), receiver.config)), "application/json")
            return
        if path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            while True:
                payload = json.dumps(store.snapshot(receiver.running(), receiver.config), separators=(",", ":"))
                try:
                    self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    return
                time.sleep(1)
        self._send(404, "Not found")

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/start":
            receiver.start()
            self._send(200, '{"ok": true}', "application/json")
            return
        if path == "/api/stop":
            receiver.stop()
            self._send(200, '{"ok": true}', "application/json")
            return
        self._send(404, "Not found")

    def log_message(self, format, *args):
        return


def main():
    port = int(os.environ.get("ADSB_GUI_PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"ADS-B GUI running at http://127.0.0.1:{port}")
    print("The receiver starts automatically when the page loads.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        receiver.stop()
        server.server_close()


if __name__ == "__main__":
    main()
