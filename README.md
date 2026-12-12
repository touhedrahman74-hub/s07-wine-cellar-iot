# S07 – Wine Cellar IoT Monitoring System

## Project Overview
This is an IoT-based Wine Cellar Monitoring System developed for the Cloud Computing Final Project.

The system monitors temperature and humidity, calculates dew point, identifies environmental conditions, stores telemetry data, and generates alerts.

## Student Information
- Student ID: 2026512865
- Scenario: S07 – Wine Cellar
- Device ID: `s07-2026512865`

## System Architecture
- FastAPI – Backend REST API
- PostgreSQL – Telemetry and alert storage
- WebSocket – Real-time dashboard updates
- Railway – Cloud deployment and hosting

## Main Features
1. Temperature and humidity monitoring.
2. Automatic dew point calculation.
3. Environmental status classification:
   - DRY: Dew point below 4°C
   - IDEAL: Dew point from 4°C to below 10°C
   - MOULD RISK: Dew point 10°C or higher
4. High-temperature alert when temperature exceeds 18°C.
5. Silent device alert when no telemetry is received for 15 minutes.
6. Real-time monitoring dashboard.
7. Telemetry history and alert history using PostgreSQL.

## API Endpoints
- `/` – Monitoring dashboard
- `/health` – Health check
- `/api/telemetry` – Submit telemetry
- `/api/simulate` – Generate test telemetry
- `/api/history` – View telemetry history
- `/api/alerts` – View alerts
- `/ws` – WebSocket connection

## Testing Results
- Telemetry submission: Successful
- Dew point calculation: Successful
- Status classification: Successful
- PostgreSQL telemetry storage: Successful
- High-temperature alert: Successful
- Silent device alert (15 minutes): Successful

## Deployment
The application is deployed on Railway.

Dashboard: https://s07-wine-cellar-iot-production.up.railway.app

## Technologies Used
Python, FastAPI, PostgreSQL, WebSocket, Railway
