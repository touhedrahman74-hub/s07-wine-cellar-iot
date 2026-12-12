import os
import psycopg
from psycopg.rows import dict_row
import asyncio
import math
import random
from datetime import datetime, timezone

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

app = FastAPI(title="S07 Wine Cellar IoT")

DEVICE_ID = "s07-2026512865"
SCENARIO = "S07"
SILENT_LIMIT_SECONDS = 15 * 60

telemetry_history = []
alerts = []
connected_clients = set()

last_reading_time = datetime.now(timezone.utc)
silent_alert_sent = False
monitor_task = None

DATABASE_URL = os.environ["DATABASE_URL"]


def get_db_connection():
    return psycopg.connect(
        DATABASE_URL,
        row_factory=dict_row
    )


def initialize_database():
    with get_db_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS telemetry (
                id SERIAL PRIMARY KEY,
                device_id TEXT NOT NULL,
                scenario TEXT NOT NULL,
                temperature FLOAT NOT NULL,
                humidity FLOAT NOT NULL,
                dew_point FLOAT NOT NULL,
                status TEXT NOT NULL,
                timestamp TIMESTAMPTZ NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id SERIAL PRIMARY KEY,
                alert_type TEXT NOT NULL,
                message TEXT NOT NULL,
                timestamp TIMESTAMPTZ NOT NULL
            )
        """)

def calculate_dew_point(temp, humidity):
    g = (
        math.log(humidity / 100)
        + (17.62 * temp) / (243.12 + temp)
    )
    return round((243.12 * g) / (17.62 - g), 2)


def get_status(dew_point):
    if dew_point < 4:
        return "DRY"
    elif dew_point < 10:
        return "IDEAL"
    return "MOULD RISK"


async def broadcast(data):
    disconnected = set()

    for client in connected_clients:
        try:
            await client.send_json(data)
        except Exception:
            disconnected.add(client)

    connected_clients.difference_update(disconnected)


async def silent_device_monitor():
    global silent_alert_sent

    while True:
        await asyncio.sleep(5)

        elapsed = (
            datetime.now(timezone.utc) - last_reading_time
        ).total_seconds()

        if elapsed >= SILENT_LIMIT_SECONDS and not silent_alert_sent:
            silent_alert_sent = True

            alert = {
                "type": "SILENT DEVICE",
                "message": (
                    f"[S07] ALERT: No telemetry received "
                    f"from {DEVICE_ID} for 15 minutes."
                ),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }

            alerts.insert(0, alert)

            with get_db_connection() as conn:
                conn.execute(
                    """
                    INSERT INTO alerts (alert_type, message, timestamp)
                    VALUES (%s, %s, %s)
                    """,
                    (
                        alert["type"],
                        alert["message"],
                        alert["timestamp"]
                    )
                )

            await broadcast({"type": "alert", "data": alert})
@app.on_event("startup")
async def start_monitor():
    global monitor_task
    monitor_task = asyncio.create_task(silent_device_monitor())


@app.on_event("shutdown")
async def stop_monitor():
    global monitor_task
    if monitor_task:
        monitor_task.cancel()


@app.get("/health")
def health():
    return {"status": "running", "scenario": SCENARIO}


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return """
    <!DOCTYPE html>
    <html>
    <head>
      <title>S07 Wine Cellar Dashboard</title>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <style>
        body {font-family:Arial;background:#101827;color:white;
              margin:30px;text-align:center}
        .card {background:#1e293b;padding:20px;margin:12px;
               border-radius:12px;display:inline-block;min-width:150px}
        button {padding:12px 20px;background:#16a34a;color:white;
                border:0;border-radius:8px;cursor:pointer}
        #status {font-size:25px;font-weight:bold}
        #timer {font-size:22px}
        .danger {color:#ef4444}
        pre {text-align:left;white-space:pre-wrap}
      </style>
    </head>
    <body>
      <h1>Wine Cellar IoT Dashboard</h1>
      <p>Device: s07-2026512865 | Scenario: S07</p>

      <div class="card">
        <h3>Temperature</h3><h2 id="temp">-- °C</h2>
      </div>
      <div class="card">
        <h3>Humidity</h3><h2 id="humidity">-- %</h2>
      </div>
      <div class="card">
        <h3>Dew Point</h3><h2 id="dew">-- °C</h2>
      </div>
      <div class="card">
        <h3>Status</h3><h2 id="status">Waiting</h2>
      </div>

      <div class="card">
        <h3>Time Since Last Reading</h3>
        <div id="timer">No data</div>
      </div>

      <p><button onclick="sendTelemetry()">Send Test Telemetry</button></p>

      <h2>Alerts</h2>
      <pre id="alerts">No alerts yet</pre>

      <h2>Recent Telemetry</h2>
      <pre id="history">Waiting for data...</pre>

      <script>
        let lastTime = null;

        async function sendTelemetry() {
          const response = await fetch('/api/simulate', {method:'POST'});
          const data = await response.json();
          console.log(data);
          await loadData();
        }

        function showTelemetry(d) {
          document.getElementById('temp').innerText = d.temperature + ' °C';
          document.getElementById('humidity').innerText = d.humidity + ' %';
          document.getElementById('dew').innerText = d.dewPoint + ' °C';
          document.getElementById('status').innerText = d.status;
          lastTime = new Date(d.timestamp).getTime();
          refreshTimer();
        }

        function refreshTimer() {
          const el = document.getElementById('timer');
          if (!lastTime) return;
          const seconds = Math.floor((Date.now()-lastTime)/1000);
          el.innerText = seconds + ' seconds';
          el.className = seconds > 150 ? 'danger' : '';
        }

        async function loadData() {
          const h = await fetch('/api/history');
          const history = await h.json();
          document.getElementById('history').innerText =
            JSON.stringify(history, null, 2);
          if (history.length) showTelemetry(history[0]);

          const a = await fetch('/api/alerts');
          document.getElementById('alerts').innerText =
            JSON.stringify(await a.json(), null, 2);
        }

        const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
        const ws = new WebSocket(protocol + '//' + location.host + '/ws');

        ws.onmessage = (event) => {
          const message = JSON.parse(event.data);
          if (message.type === 'telemetry') {
            showTelemetry(message.data);
            loadData();
          }
          if (message.type === 'alert') loadData();
        };

        setInterval(refreshTimer, 1000);
        loadData();
      </script>
    </body>
    </html>
    """


@app.post("/api/telemetry")
async def receive_telemetry(data: dict):
    global last_reading_time, silent_alert_sent

    temp = float(data["temperature"])
    humidity = float(data["humidity"])

    if not -50 <= temp <= 80:
        return {"error": "Invalid temperature"}

    if not 0 < humidity <= 100:
        return {"error": "Invalid humidity"}

    dew_point = calculate_dew_point(temp, humidity)

    telemetry = {
        "deviceId": DEVICE_ID,
        "scenario": SCENARIO,
        "temperature": temp,
        "humidity": humidity,
        "dewPoint": dew_point,
        "status": get_status(dew_point),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

    telemetry_history.insert(0, telemetry)
    telemetry_history[:] = telemetry_history[:100]

    
with get_db_connection() as conn:
    conn.execute(
        """
        INSERT INTO telemetry
        (device_id, scenario, temperature, humidity,
         dew_point, status, timestamp)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            telemetry["deviceId"],
            telemetry["scenario"],
            telemetry["temperature"],
            telemetry["humidity"],
            telemetry["dewPoint"],
            telemetry["status"],
            telemetry["timestamp"]
        )
    )


    last_reading_time = datetime.now(timezone.utc)
    silent_alert_sent = False

    await broadcast({"type": "telemetry", "data": telemetry})

    if temp > 18:
        alert = {
            "type": "HIGH TEMPERATURE",
            "message": (
                f"[S07] WineCellar ALERT: {temp} C, {humidity} %"
            ),
            "timestamp": telemetry["timestamp"]
              }
        alerts.insert(0, alert)

        with get_db_connection() as conn:
            conn.execute(
                """
                INSERT INTO alerts (alert_type, message, timestamp)
                VALUES (%s, %s, %s)
                """,
                (
                    alert["type"],
                    alert["message"],
                    alert["timestamp"]
                )
            )

        await broadcast({"type": "alert", "data": alert})

    return telemetry
    return await receive_telemetry({
        "temperature": round(random.uniform(12, 21), 2),
        "humidity": round(random.uniform(55, 95), 2)
    })


@app.get("/api/history")
def history():
    return telemetry_history


@app.get("/api/alerts")
def get_alerts():
    return alerts


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connected_clients.add(websocket)

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connected_clients.discard(websocket)

