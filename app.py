
import os
import asyncio
import math
import random
import smtplib
from email.message import EmailMessage
from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse


app = FastAPI(title="S07 Wine Cellar IoT")

DEVICE_ID = "s07-2026512865"
SCENARIO = "S07"
SILENT_LIMIT_SECONDS = 15 * 60

DATABASE_URL = os.environ["DATABASE_URL"]

SMTP_USERNAME = os.getenv("SMTP_USERNAME")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
ALERT_EMAIL = os.getenv("ALERT_EMAIL")

telemetry_history = []
alerts = []
connected_clients = set()

last_reading_time = datetime.now(timezone.utc)
silent_alert_sent = False
monitor_task = None


# ---------------- EMAIL ALERT ----------------

def send_email_alert(temp, humidity):

    if not SMTP_USERNAME or not SMTP_PASSWORD or not ALERT_EMAIL:
        print("Email settings are missing.")
        return False

    msg = EmailMessage()
    msg["Subject"] = "S07 Wine Cellar - HIGH TEMPERATURE ALERT"
    msg["From"] = SMTP_USERNAME
    msg["To"] = ALERT_EMAIL

    msg.set_content(
        f"""
WINE CELLAR HIGH TEMPERATURE ALERT

Device ID: {DEVICE_ID}
Scenario: {SCENARIO}
Temperature: {temp} C
Humidity: {humidity} %

Warning: Temperature exceeded 18 C.
Please check the wine cellar.
"""
    )

    try:
        with smtplib.SMTP_SSL(
            "smtp.gmail.com", 465, timeout=20
        ) as server:

            server.login(
                SMTP_USERNAME,
                SMTP_PASSWORD.replace(" ", "")
            )

            server.send_message(msg)

        print("Gmail alert sent successfully!")
        return True

    except Exception as e:
        print("Email sending failed:", e)
        return False


# ---------------- DATABASE ----------------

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


# ---------------- DEW POINT ----------------

def calculate_dew_point(temp, humidity):

    g = (
        math.log(humidity / 100)
        + (17.62 * temp) / (243.12 + temp)
    )

    return round(
        (243.12 * g) / (17.62 - g), 2
    )


def get_status(dew_point):

    if dew_point < 4:
        return "DRY"

    elif dew_point < 10:
        return "IDEAL"

    return "MOULD RISK"


# ---------------- WEBSOCKET ----------------

async def broadcast(data):

    disconnected = set()

    for client in connected_clients:

        try:
            await client.send_json(data)

        except Exception:
            disconnected.add(client)

    connected_clients.difference_update(disconnected)


# ---------------- SILENT DEVICE MONITOR ----------------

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
                    INSERT INTO alerts
                    (alert_type, message, timestamp)
                    VALUES (%s, %s, %s)
                    """,
                    (
                        alert["type"],
                        alert["message"],
                        alert["timestamp"]
                    )
                )

            await broadcast({
                "type": "alert",
                "data": alert
            })


# ---------------- STARTUP ----------------

@app.on_event("startup")
async def start_monitor():

    global monitor_task

    initialize_database()

    monitor_task = asyncio.create_task(
        silent_device_monitor()
    )


@app.on_event("shutdown")
async def stop_monitor():

    global monitor_task

    if monitor_task:
        monitor_task.cancel()


# ---------------- HEALTH CHECK ----------------

@app.get("/health")
def health():

    return {
        "status": "running",
        "scenario": SCENARIO
    }


# ---------------- DASHBOARD ----------------

@app.get("/", response_class=HTMLResponse)
def dashboard():

    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>S07 Wine Cellar Dashboard</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">

        <style>
            body {
                font-family: Arial;
                background: #101827;
                color: white;
                margin: 30px;
                text-align: center;
            }

            .card {
                background: #1e293b;
                padding: 20px;
                margin: 12px;
                border-radius: 12px;
                display: inline-block;
                min-width: 150px;
            }

            button {
                padding: 12px 20px;
                background: #16a34a;
                color: white;
                border: 0;
                border-radius: 8px;
                cursor: pointer;
            }

            #status {
                font-size: 25px;
                font-weight: bold;
            }

            #timer {
                font-size: 22px;
            }

            .danger {
                color: #ef4444;
            }

            pre {
                text-align: left;
                white-space: pre-wrap;
                overflow-wrap: anywhere;
            }
        </style>
    </head>

    <body>

        <h1>Wine Cellar IoT Dashboard</h1>

        <p>Device: s07-2026512865 | Scenario: S07</p>

        <div class="card">
            <h3>Temperature</h3>
            <h2 id="temp">-- °C</h2>
        </div>

        <div class="card">
            <h3>Humidity</h3>
            <h2 id="humidity">-- %</h2>
        </div>

        <div class="card">
            <h3>Dew Point</h3>
            <h2 id="dew">-- °C</h2>
        </div>

        <div class="card">
            <h3>Status</h3>
            <h2 id="status">Waiting</h2>
        </div>

        <div class="card">
            <h3>Time Since Last Reading</h3>
            <div id="timer">No data</div>
        </div>

        <p>
            <button onclick="sendTelemetry()">
                Send Test Telemetry
            </button>
        </p>

        <h2>Alerts</h2>
        <pre id="alerts">No alerts yet</pre>

        <h2>Recent Telemetry</h2>
        <pre id="history">Waiting for data...</pre>

        <script>

            let lastTime = null;

            async function sendTelemetry() {

                const response = await fetch(
                    '/api/simulate',
                    {method: 'POST'}
                );

                const data = await response.json();

                console.log(data);

                await loadData();
            }

            function showTelemetry(d) {

                document.getElementById('temp').innerText =
                    d.temperature + ' °C';

                document.getElementById('humidity').innerText =
                    d.humidity + ' %';

                document.getElementById('dew').innerText =
                    d.dewPoint + ' °C';

                document.getElementById('status').innerText =
                    d.status;

                lastTime = new Date(d.timestamp).getTime();

                refreshTimer();
            }

            function refreshTimer() {

                const el = document.getElementById('timer');

                if (!lastTime) return;

                const seconds = Math.floor(
                    (Date.now() - lastTime) / 1000
                );

                el.innerText = seconds + ' seconds';

                el.className = seconds > 150 ? 'danger' : '';
            }

            async function loadData() {

                const h = await fetch('/api/history');
                const history = await h.json();

                document.getElementById('history').innerText =
                    JSON.stringify(history, null, 2);

                if (history.length > 0) {
                    showTelemetry(history[0]);
                }

                const a = await fetch('/api/alerts');
                const alertData = await a.json();

                document.getElementById('alerts').innerText =
                    JSON.stringify(alertData, null, 2);
            }

            const protocol =
                location.protocol === 'https:' ? 'wss:' : 'ws:';

            const ws = new WebSocket(
                protocol + '//' + location.host + '/ws'
            );

            ws.onmessage = (event) => {

                const message = JSON.parse(event.data);

                if (message.type === 'telemetry') {
                    showTelemetry(message.data);
                    loadData();
                }

                if (message.type === 'alert') {
                    loadData();
                }
            };

            setInterval(refreshTimer, 1000);

            loadData();

        </script>

    </body>
    </html>
    """


# ---------------- RECEIVE TELEMETRY ----------------

@app.post("/api/telemetry")
async def receive_telemetry(data: dict):

    global last_reading_time, silent_alert_sent

    temp = float(data["temperature"])
    humidity = float(data["humidity"])

    if not -50 <= temp <= 80:
        return {"error": "Invalid temperature"}

    if not 0 < humidity <= 100:
        return {"error": "Invalid humidity"}

    dew_point = calculate_dew_point(
        temp,
        humidity
    )

    timestamp = datetime.now(timezone.utc)

    telemetry = {
        "deviceId": DEVICE_ID,
        "scenario": SCENARIO,
        "temperature": temp,
        "humidity": humidity,
        "dewPoint": dew_point,
        "status": get_status(dew_point),
        "timestamp": timestamp.isoformat()
    }

    telemetry_history.insert(0, telemetry)
    telemetry_history[:] = telemetry_history[:100]

    # Save telemetry to PostgreSQL

    with get_db_connection() as conn:

        conn.execute(
            """
            INSERT INTO telemetry
            (
                device_id,
                scenario,
                temperature,
                humidity,
                dew_point,
                status,
                timestamp
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                telemetry["deviceId"],
                telemetry["scenario"],
                telemetry["temperature"],
                telemetry["humidity"],
                telemetry["dewPoint"],
                telemetry["status"],
                timestamp
            )
        )

    last_reading_time = datetime.now(timezone.utc)
    silent_alert_sent = False

    await broadcast({
        "type": "telemetry",
        "data": telemetry
    })

    # HIGH TEMPERATURE ALERT

    if temp > 18:

        alert = {
            "type": "HIGH TEMPERATURE",
            "message": (
                f"[S07] WineCellar ALERT: "
                f"{temp} C, {humidity} %"
            ),
            "timestamp": timestamp.isoformat()
        }

        alerts.insert(0, alert)

        with get_db_connection() as conn:

            conn.execute(
                """
                INSERT INTO alerts
                (alert_type, message, timestamp)
                VALUES (%s, %s, %s)
                """,
                (
                    alert["type"],
                    alert["message"],
                    timestamp
                )
            )

        await broadcast({
            "type": "alert",
            "data": alert
        })

        # SEND GMAIL EMAIL ALERT

        await asyncio.to_thread(
            send_email_alert,
            temp,
            humidity
        )

    return telemetry


# ---------------- SIMULATE TELEMETRY ----------------

@app.post("/api/simulate")
async def simulate():

    return await receive_telemetry({
        "temperature": round(
            random.uniform(12, 21), 2
        ),
        "humidity": round(
            random.uniform(55, 95), 2
        )
    })


# ---------------- TELEMETRY HISTORY ----------------

@app.get("/api/history")
def history():

    with get_db_connection() as conn:

        rows = conn.execute(
            """
            SELECT
                device_id AS "deviceId",
                scenario,
                temperature,
                humidity,
                dew_point AS "dewPoint",
                status,
                timestamp
            FROM telemetry
            ORDER BY id DESC
            LIMIT 100
            """
        ).fetchall()

    return rows


# ---------------- ALERT HISTORY ----------------

@app.get("/api/alerts")
def get_alerts():

    with get_db_connection() as conn:

        rows = conn.execute(
            """
            SELECT
                alert_type AS type,
                message,
                timestamp
            FROM alerts
            ORDER BY id DESC
            LIMIT 100
            """
        ).fetchall()

    return rows


# ---------------- WEBSOCKET ENDPOINT ----------------

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):

    await websocket.accept()

    connected_clients.add(websocket)

    try:

        while True:
            await websocket.receive_text()

    except WebSocketDisconnect:
        connected_clients.discard(websocket)
