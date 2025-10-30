# Live Content Playback Orchestrator

A comprehensive live content monitoring and alerting system for streaming infrastructure, providing real-time validation, failure detection, and integrated JIRA-Slack notifications.

## Overview

The Live Content Playback Orchestrator is an enterprise-grade monitoring solution designed for live streaming operations. It continuously monitors live content streams, validates segment integrity, detects playback failures, and provides instant alerting through integrated JIRA ticket creation and Slack notifications. The system helps ensure an optimal viewer experience by proactively identifying and reporting streaming issues.

## Key Features

- **Live Content Monitoring**: Real-time monitoring of live streams with segment-level validation.
- **Intelligent Alert System**: Automated JIRA ticket creation for critical failures with Slack integration
- **Real-Time Dashboard**: Live updates of content status with comprehensive monitoring metrics.
- **Segment Validation**: Advanced validation of HLS/DASH segments with continuity checks.
- **Failure Detection & Recovery**: Automatic detection of manifest errors, segment failures, and latency issues.
- **Multi-Channel Alerting**: Integrated JIRA-Slack workflow for streamlined incident management.
- **Scalable Architecture**: Docker-based deployment supporting production environments.
- **Stop/Start Controls**: Individual and bulk content monitoring controls for operational flexibility.

## Screenshots

Here's a glimpse of the Playback Orchestrator dashboard:

**Main Dashboard**
*An overview of monitoring activities and key statistics.*
![Main Dashboard](./images/dashboard.png)

**Live Content Monitor**
*Real-time view of all monitored content streams and their segment health.*
![Live Content Monitor](./images/live-monitor.png)

**Validation & Alerts**
*A dedicated view for running validations and reviewing system alerts.*
![Validation & Alerts](./images/validation-alerts.png)

## Project Structure

```
playback-orchestrator/
├── app.py                          # Main FastAPI application server
├── requirements.txt                # Python dependencies
├── Dockerfile                      # Docker configuration
├── docker-compose.yml              # Docker Compose setup
├── services/                       # Core service modules
│   ├── alert_service.py            # JIRA-Slack alert integration
│   ├── validation_service.py       # Content validation logic
│   └── ...
├── frontend/                       # React dashboard
│   ├── package.json
│   ├── public/
│   │   └── index.html
│   └── src/
│       ├── App.js                  # Main application component
│       ├── LiveContentApp.js       # Live content monitoring
│       ├── components/
│       │   ├── Dashboard.js        # Main dashboard component
│       │   └── ValidationDashboard.js
│       └── config/
│           └── environments.js     # Environment configuration
└── README.md
```

## Setup Instructions

### 1. Create the Project Directory

```bash
mkdir -p playback-orchestrator/frontend/src playback-orchestrator/frontend/public
cd playback-orchestrator
```

### 2. Create Backend Files

Create `app.py` and `requirements.txt` files using the code provided in this project.

### 3. Create Frontend Files

Create the following files in the frontend directory:
- `frontend/package.json`: Package configuration
- `frontend/src/App.js`: Main React component
- `frontend/src/App.css`: CSS styles
- `frontend/src/index.js`: React entry point

For `frontend/src/index.js`, use this basic setup:

```javascript
import React from 'react';
import ReactDOM from 'react-dom/client';
import './App.css';
import App from './App';

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
```

Create a basic `frontend/public/index.html`:

```html
<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="theme-color" content="#000000" />
    <meta name="description" content="Playback Orchestrator Dashboard" />
    <title>Playback Orchestrator Dashboard</title>
  </head>
  <body>
    <noscript>You need to enable JavaScript to run this app.</noscript>
    <div id="root"></div>
  </body>
</html>
```

### 4. Create Docker Configuration

Create the `Dockerfile` and `docker-compose.yml` files as provided.

### 5. Setup Environment Variables

Create a `.env` file with your desired configuration:
```bash
# Slack Integration
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/your-webhook-url
SLACK_CHANNEL_ID=#playback-alerts

# JIRA Integration
JIRA_URL=https://your-jira-instance.atlassian.net
JIRA_USERNAME=your-email@example.com
JIRA_API_TOKEN=your-jira-api-token
JIRA_PROJECT_KEY=PO

# Environment
ENVIRONMENT=production
API_BASE_URL=https://api.example.com
SEGMENT_CHECK_INTERVAL=5

# Alert Configuration
ALERT_COOLDOWN_SECONDS=300
JIRA_SEVERITY_THRESHOLD=high
```

### 6. Start the Application

Run the following command to build and start all services:

```bash
docker-compose up --build
```

### 7. Access the Dashboard

- Frontend Dashboard: http://localhost:3000
- Backend API: http://localhost:8000/docs

## API Endpoints & Development

### Live Content Monitoring

- `GET /api/live-content`: List all live content being monitored.
- `GET /api/live-content/{content_id}`: Get details for specific content.
- `POST /api/live-content/add`: Add and start monitoring content.
- `POST /api/live-content/stop/{content_id}`: Stop monitoring specific content.
- `WebSocket /ws`: Real-time updates for dashboard.

### Alert Management

- `GET /api/alerts/history`: Get alert history with pagination.
- `GET /api/alerts/stats`: Get alert statistics and metrics.
- `POST /api/alerts/test`: Send test alert (development only).

### Validation Services
- `POST /api/validation/validate-content`: Trigger manual validation for a content ID.
- `POST /api/validation/validate-manifest`: Validate a manifest URL.
- `POST /api/validation/validate-segments`: Validate a list of segment URLs.

## Development

While `docker-compose` is great for running the entire stack, you might want to run the frontend and backend services separately during development.

### Backend

1.  Navigate to the project root.
2.  Create a virtual environment: `python -m venv venv`
3.  Activate it: `source venv/bin/activate`
4.  Install dependencies: `pip install -r requirements.txt`
5.  Run the server: `uvicorn app:app --reload`

### Frontend

1.  Navigate to the `frontend` directory: `cd frontend`
2.  Install dependencies: `npm install`
3.  Start the development server: `npm start`

The frontend will be available at `http://localhost:3000`.

### Health & Configuration

- `GET /api/health`: Simple health check to verify the service is running.
- `GET /api/config`: Get current environment configuration.

## Configuration Options

### Alert System Configuration

- `JIRA_SEVERITY_THRESHOLD`: Minimum severity level for JIRA ticket creation (high/critical)
- `ALERT_COOLDOWN_SECONDS`: Cooldown period between duplicate alerts (default: 300)
- `SLACK_WEBHOOK_URL`: Slack workspace webhook URL
- `JIRA_PROJECT_KEY`: JIRA project key for playback issues (default: PO)

### Content Monitoring Configuration

- `SEGMENT_CHECK_INTERVAL`: Interval between segment checks (seconds)
- `SEGMENT_RETRY_ATTEMPTS`: Number of retry attempts for failed segments
- `LATENCY_THRESHOLD`: Maximum acceptable latency before alerting (seconds)
- `API_URL`: Base URL for your content provider's API

### Environment-Specific Settings

- `ENVIRONMENT`: Deployment environment (development/staging/production)
- `LOG_LEVEL`: Logging level for application (DEBUG/INFO/WARNING/ERROR)

## Implementation Details

### Alert Service Architecture

The enhanced alert system implements a JIRA-first workflow:

1. **JIRA Ticket Creation**: For HIGH/CRITICAL severity alerts, creates detailed JIRA tickets with:
   - Live streaming failure details
   - Content ID and environment information
   - Failure categorization and priority mapping

2. **Slack Integration**: Sends enriched Slack notifications including:
   - JIRA ticket ID and clickable links
   - Failure details and severity indicators
   - Content-specific information

3. **Error Handling**: Graceful degradation ensures Slack alerts are sent even if JIRA creation fails

### Backend Components

The FastAPI backend provides:
- **AlertService**: Centralized alert management with JIRA-Slack integration
- **ValidationService**: Content validation and segment integrity checks
- **WebSocket Support**: Real-time dashboard updates
- **Asynchronous Processing**: Non-blocking content monitoring

### Frontend Components

The React dashboard offers:
- **Live Content Monitoring**: Real-time status of live streams
- **Alert Visualization**: Visual indicators for different alert severities
- **Control Interface**: Start/stop monitoring for individual or bulk content
- **Validation Dashboard**: Detailed validation results and metrics
- **Environment Switching**: Support for different deployment environments

## Extending the Solution

### Adding Authentication

To add authentication, consider using FastAPI's built-in security features:

```python
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm

# Add to app.py
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

@app.post("/token")
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    # Implement authentication logic
    pass
```

### Persistent Storage

To add database storage, use SQLAlchemy:

```bash
pip install sqlalchemy alembic
```

Add database configuration to the application.

### Custom Alert Channels

To extend beyond Slack, implement additional notification channels:

```python
async def send_email_alert(video_id, segment_id, error_message):
    # Email notification logic
    pass
```

## Troubleshooting

### Connection Issues

If you encounter WebSocket connection issues:
- Check that port 8000 is not in use
- Ensure your browser supports WebSockets
- Verify network connectivity between containers

### Integration Issues

**Slack Integration**:
- Verify webhook URL is correct.
- Ensure the webhook has permissions for the configured channel.

**JIRA Integration**:
- Confirm JIRA API token has permissions for the specified project.
- Verify JIRA URL is correct.
- Check that issue types (Bug, Incident, Task) exist in project
- Ensure user has create issue permissions

**Content Monitoring**:
- Verify your provider's API endpoints are accessible
- Check content ID formats
- Ensure network connectivity to CDN endpoints
- Validate HLS/DASH manifest URLs are reachable

**Environment Configuration**:
- Confirm environment variables are set correctly for your infrastructure
- Verify Docker network configuration
- Check firewall rules for external API access

## License

This project is licensed under the MIT License.
