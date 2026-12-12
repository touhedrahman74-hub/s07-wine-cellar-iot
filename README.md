
# S07 – Wine Cellar IoT Monitoring System

## Project Overview
This is an IoT-based Wine Cellar Monitoring System developed for the Cloud Computing Final Project.

The system monitors temperature and humidity, calculates dew point, identifies environmental conditions, stores telemetry data, and generates automatic alerts through the dashboard and Gmail.

## Student Information
- Student ID: 2026512865
- Scenario: S07 – Wine Cellar
- Device ID: `s07-2026512865`

## System Architecture
- FastAPI – Backend REST API
- PostgreSQL – Telemetry and alert storage
- WebSocket – Real-time dashboard updates
- Railway – Cloud deployment and hosting
- Gmail SMTP – Email notifications for high-temperature alerts

## Main Features
1. Temperature and humidity monitoring.
2. Automatic dew point calculation.
3. Environmental status classification:
   - DRY: Dew point below 4°C
   - IDEAL: Dew point from 4°C to below 10°C
   - MOULD RISK: Dew point 10°C or higher
4. High-temperature alert when temperature exceeds 18°C.
5. Automatic Gmail email notification when temperature exceeds 18°C.
6. Silent device alert when no telemetry is received for 15 minutes.
7. Real-time monitoring dashboard.
8. Telemetry history and alert history using PostgreSQL.
9. WebSocket-based live updates.

## Dew Point Calculation
The system uses the Magnus formula:

```text
g = ln(RH / 100) + (17.62 × T) / (243.12 + T)

Dew Point = (243.12 × g) / (17.62 - g)
```

Where:
- T = Temperature in Celsius
- RH = Relative Humidity in percentage

## Alert Configuration

### High Temperature Alert
- Trigger condition: Temperature > 18°C
- Action: Save alert in PostgreSQL and send a Gmail notification.
- Email includes device ID, temperature, humidity, and warning message.

### Silent Device Alert
- Trigger condition: No telemetry received for 15 minutes.
- Action: Generate and store a silent device alert.

## API Endpoints
- `/` – Monitoring dashboard
- `/health` – Health check
- `/api/telemetry` – Submit telemetry
- `/api/simulate` – Generate test telemetry
- `/api/history` – View telemetry history
- `/api/alerts` – View alerts
- `/ws` – WebSocket connection

## Testing Results

| Test | Result |
|---|---|
| Telemetry submission | Successful |
| Dew point calculation | Successful |
| Status classification | Successful |
| PostgreSQL telemetry storage | Successful |
| High-temperature alert | Successful |
| Silent device alert (15 minutes) | Successful |
| Gmail email notification | Successful |
| Real-time dashboard updates | Successful |

### Gmail Alert Test
- Test temperature: 20°C
- Alert condition: Temperature exceeded 18°C
- Result: Gmail notification successfully received.

## Deployment
The application is deployed on Railway.

**Live Dashboard:**  
https://s07-wine-cellar-iot-production.up.railway.app

**GitHub Repository:**  
https://github.com/touhedrahman74-hub/s07-wine-cellar-iot

## Technologies Used
- Python
- FastAPI
- PostgreSQL
- WebSocket
- SMTP / Gmail
- Railway

## Important Implementation Note
Due to Azure for Students activation limitations, Railway was used as the cloud hosting platform for this implementation.

The current implementation uses FastAPI, PostgreSQL, and WebSocket as alternatives for demonstrating the monitoring pipeline. It does not claim to be a direct deployment using Azure IoT Hub, Azure Functions, Cosmos DB, or Azure SignalR.
