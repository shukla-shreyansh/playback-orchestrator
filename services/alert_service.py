import asyncio
import logging
import json
import os
from typing import Dict, List, Optional, Any
import aiohttp
import requests
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)

class AlertSeverity(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

class AlertType(Enum):
    MANIFEST_ERROR = "manifest_error"
    SEGMENT_FAILURE = "segment_failure"
    LATENCY_WARNING = "latency_warning"
    CONTINUITY_FAILURE = "continuity_failure"
    VALIDATION_FAILURE = "validation_failure"
    SERVICE_ERROR = "service_error"

class Alert:
    def __init__(
        self,
        alert_type: AlertType,
        severity: AlertSeverity,
        title: str,
        message: str,
        content_id: str = None,
        details: Dict = None
    ):
        self.alert_type = alert_type
        self.severity = severity
        self.title = title
        self.message = message
        self.content_id = content_id
        self.details = details or {}
        self.timestamp = datetime.now().isoformat()
        self.alert_id = f"{alert_type.value}_{int(datetime.now().timestamp())}"

class SlackNotifier:
    def __init__(self, webhook_url: str = None, channel_id: str = None):
        self.webhook_url = webhook_url or os.environ.get("SLACK_WEBHOOK_URL")
        self.channel_id = channel_id or os.environ.get("SLACK_CHANNEL_ID", "#playback-alerts")
        self.session = None

    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    def _get_severity_color(self, severity: AlertSeverity) -> str:
        color_map = {
            AlertSeverity.LOW: "#36a64f",
            AlertSeverity.MEDIUM: "#ff9500",
            AlertSeverity.HIGH: "#ff0000",
            AlertSeverity.CRITICAL: "#8B0000"
        }
        return color_map.get(severity, "#808080")

    async def send_alert(self, alert: Alert, jira_ticket_key: str = None) -> bool:
        """Send alert to Slack with optional JIRA ticket information"""
        if not self.webhook_url:
            logger.warning("Slack webhook URL not configured")
            return False

        try:
            if not self.session:
                self.session = aiohttp.ClientSession()

            color = self._get_severity_color(alert.severity)

            # Build main message text with JIRA ticket if available
            main_text = f"*Playback Orchestrator Alert*"
            if jira_ticket_key:
                jira_url = f"{os.environ.get('JIRA_URL', 'https://your-jira-instance.atlassian.net')}/browse/{jira_ticket_key}"
                main_text += f"\n🎫 *JIRA Ticket:* <{jira_url}|{jira_ticket_key}>"

            payload = {
                "text": main_text,
                "attachments": [
                    {
                        "color": color,
                        "title": alert.title,
                        "text": alert.message,
                        "fields": [
                            {
                                "title": "Severity",
                                "value": alert.severity.value.upper(),
                                "short": True
                            },
                            {
                                "title": "Alert Type",
                                "value": alert.alert_type.value.replace("_", " ").title(),
                                "short": True
                            }
                        ],
                        "footer": "Playback Orchestrator",
                        "ts": int(datetime.now().timestamp())
                    }
                ]
            }

            # Add JIRA ticket field if available
            if jira_ticket_key:
                payload["attachments"][0]["fields"].append({
                    "title": "JIRA Ticket",
                    "value": f"<{jira_url}|{jira_ticket_key}>",
                    "short": True
                })

            if alert.content_id:
                payload["attachments"][0]["fields"].append({
                    "title": "Content ID",
                    "value": alert.content_id,
                    "short": True
                })

            if alert.details:
                details_text = "\n".join([f"• {k}: {v}" for k, v in alert.details.items()])
                payload["attachments"][0]["fields"].append({
                    "title": "Failure Details",
                    "value": f"```{details_text}```",
                    "short": False
                })

            async with self.session.post(
                self.webhook_url,
                json=payload,
                timeout=10
            ) as response:
                if response.status == 200:
                    logger.info(f"Slack alert sent successfully: {alert.alert_id} with JIRA ticket: {jira_ticket_key or 'None'}")
                    return True
                else:
                    logger.error(f"Failed to send Slack alert: {response.status}")
                    return False

        except Exception as e:
            logger.error(f"Error sending Slack alert: {str(e)}")
            return False

class JiraNotifier:
    def __init__(
        self,
        base_url: str = None,
        username: str = None,
        api_token: str = None,
        project_key: str = None
    ):
        self.base_url = base_url or os.environ.get("JIRA_URL", "https://your-jira-instance.atlassian.net")
        self.username = username or os.environ.get("JIRA_USERNAME", "user@example.com")
        self.api_token = api_token or os.environ.get("JIRA_API_TOKEN", "ATATT3xFfGF0lsl27-BvlJwWWnDSHmYW3cpW5qfp1pvTTxFO0Wnx_gYoyqMNbbpDJEaxZkflM1XBIsY2JsL7ewju29m81KFVug_GDjYkYDj2MEGYMU4RJbi23b5KAonZrXGtE-jMO2YqZYJ9JF2iYGDa22OQ1yEoTOAucqG9fI8ws_tXEdX1io0=037FB951")
        self.project_key = project_key or os.environ.get("JIRA_PROJECT_KEY", "PO")
        self.session = None

    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    def _get_headers(self) -> Dict[str, str]:
        import base64

        if not self.username or not self.api_token:
            return {}

        credentials = f"{self.username}:{self.api_token}"
        encoded_credentials = base64.b64encode(credentials.encode()).decode()

        return {
            "Authorization": f"Basic {encoded_credentials}",
            "Content-Type": "application/json"
        }

    def _get_priority_id(self, severity: AlertSeverity) -> str:
        priority_map = {
            AlertSeverity.LOW: "4",
            AlertSeverity.MEDIUM: "3",
            AlertSeverity.HIGH: "2",
            AlertSeverity.CRITICAL: "1"
        }
        return priority_map.get(severity, "3")

    def _get_issue_type(self, alert_type: AlertType) -> str:
        if alert_type in [AlertType.SERVICE_ERROR, AlertType.VALIDATION_FAILURE]:
            return "Bug"
        elif alert_type in [AlertType.LATENCY_WARNING]:
            return "Task"
        else:
            return "Incident"

    async def create_issue(self, alert: Alert) -> Optional[str]:
        """Create Jira issue for alert"""
        if not all([self.base_url, self.username, self.api_token, self.project_key]):
            logger.warning("Jira configuration incomplete")
            return None

        try:
            if not self.session:
                self.session = aiohttp.ClientSession()

            description = f"*Live Content Playback Alert*\n\n"
            description += f"• *Message:* {alert.message}\n"
            description += f"• *Severity:* {alert.severity.value.upper()}\n"
            description += f"• *Alert Type:* {alert.alert_type.value.replace('_', ' ').title()}\n"
            description += f"• *Timestamp:* {alert.timestamp}\n"
            description += f"• *Environment:* {os.environ.get('ENVIRONMENT', 'development')}\n"

            if alert.content_id:
                description += f"• *Content ID:* {alert.content_id}\n"

            if alert.details:
                description += f"\n*Failure Details:*\n"
                for key, value in alert.details.items():
                    description += f"• *{key}:* {value}\n"

            labels = [
                "live-content-monitoring",
                "playback-orchestrator",
                alert.alert_type.value.replace("_", "-"),
                alert.severity.value
            ]

            if alert.content_id:
                labels.append(f"content-id-{alert.content_id}")

            issue_data = {
                "fields": {
                    "project": {"key": self.project_key},
                    "summary": f"[Playback Orchestrator] {alert.title}",
                    "description": description,
                    "issuetype": {"name": self._get_issue_type(alert.alert_type)},
                    "priority": {"id": self._get_priority_id(alert.severity)},
                    "labels": labels
                }
            }

            if alert.content_id and os.environ.get("JIRA_CONTENT_ID_FIELD"):
                issue_data["fields"][os.environ.get("JIRA_CONTENT_ID_FIELD")] = alert.content_id

            url = f"{self.base_url}/rest/api/2/issue"
            headers = self._get_headers()

            async with self.session.post(
                url,
                json=issue_data,
                headers=headers,
                timeout=15
            ) as response:
                if response.status == 201:
                    result = await response.json()
                    issue_key = result.get("key")
                    logger.info(f"Jira issue created successfully: {issue_key} for content {alert.content_id}")
                    return issue_key
                else:
                    error_text = await response.text()
                    logger.error(f"Failed to create Jira issue: {response.status} - {error_text}")
                    return None

        except Exception as e:
            logger.error(f"Error creating Jira issue: {str(e)}")
            return None

    async def add_comment(self, issue_key: str, comment: str) -> bool:
        """Add comment to existing Jira issue"""
        if not all([self.base_url, self.username, self.api_token]):
            logger.warning("Jira configuration incomplete")
            return False

        try:
            if not self.session:
                self.session = aiohttp.ClientSession()

            comment_data = {
                "body": comment
            }

            url = f"{self.base_url}/rest/api/2/issue/{issue_key}/comment"
            headers = self._get_headers()

            async with self.session.post(
                url,
                json=comment_data,
                headers=headers,
                timeout=10
            ) as response:
                if response.status == 201:
                    logger.info(f"Comment added to Jira issue {issue_key}")
                    return True
                else:
                    logger.error(f"Failed to add comment to Jira issue: {response.status}")
                    return False

        except Exception as e:
            logger.error(f"Error adding comment to Jira issue: {str(e)}")
            return False

class AlertService:
    def __init__(self):
        self.slack_notifier = SlackNotifier()
        self.jira_notifier = JiraNotifier()
        self.alert_history: List[Alert] = []
        self.max_history = 1000

        self.slack_enabled = bool(os.environ.get("SLACK_WEBHOOK_URL"))
        self.jira_enabled = bool(
            os.environ.get("JIRA_URL", "https://your-jira-instance.atlassian.net") and
            os.environ.get("JIRA_USERNAME", "user@example.com") and
            os.environ.get("JIRA_API_TOKEN", "ATATT3xFfGF0lsl27-BvlJwWWnDSHmYW3cpW5qfp1pvTTxFO0Wnx_gYoyqMNbbpDJEaxZkflM1XBIsY2JsL7ewju29m81KFVug_GDjYkYDj2MEGYMU4RJbi23b5KAonZrXGtE-jMO2YqZYJ9JF2iYGDa22OQ1yEoTOAucqG9fI8ws_tXEdX1io0=037FB951")
        )

        self.jira_severity_threshold = AlertSeverity.HIGH
        self.alert_cooldown = 300
        self.recent_alerts: Dict[str, datetime] = {}

    def _should_send_alert(self, alert: Alert) -> bool:
        alert_key = f"{alert.alert_type.value}_{alert.content_id or 'global'}"

        if alert_key in self.recent_alerts:
            last_sent = self.recent_alerts[alert_key]
            time_diff = (datetime.now() - last_sent).total_seconds()

            if time_diff < self.alert_cooldown:
                logger.info(f"Alert {alert_key} suppressed due to cooldown")
                return False

        self.recent_alerts[alert_key] = datetime.now()
        return True

    async def send_alert(self, alert: Alert) -> Dict[str, Any]:
        """Send alert through configured channels - JIRA first, then Slack with ticket info"""
        if not self._should_send_alert(alert):
            return {"sent": False, "reason": "cooldown"}

        self.alert_history.append(alert)
        if len(self.alert_history) > self.max_history:
            self.alert_history.pop(0)

        results = {
            "alert_id": alert.alert_id,
            "sent": False,
            "channels": {},
            "jira_ticket": None
        }

        # Step 1: Create JIRA ticket first for failures
        jira_ticket_key = None
        if self.jira_enabled and alert.severity.value in [AlertSeverity.HIGH.value, AlertSeverity.CRITICAL.value]:
            try:
                async with self.jira_notifier as notifier:
                    jira_ticket_key = await notifier.create_issue(alert)
                    results["channels"]["jira"] = {
                        "success": bool(jira_ticket_key),
                        "issue_key": jira_ticket_key,
                        "timestamp": datetime.now().isoformat()
                    }
                    if jira_ticket_key:
                        results["sent"] = True
                        results["jira_ticket"] = jira_ticket_key
                        logger.info(f"JIRA ticket created: {jira_ticket_key} for alert {alert.alert_id}")
            except Exception as e:
                logger.error(f"Jira notification error: {str(e)}")
                results["channels"]["jira"] = {
                    "success": False,
                    "error": str(e)
                }

        # Step 2: Send Slack alert with JIRA ticket information
        if self.slack_enabled:
            try:
                async with self.slack_notifier as notifier:
                    slack_success = await notifier.send_alert(alert, jira_ticket_key)
                    results["channels"]["slack"] = {
                        "success": slack_success,
                        "timestamp": datetime.now().isoformat(),
                        "included_jira_ticket": bool(jira_ticket_key)
                    }
                    if slack_success:
                        results["sent"] = True
            except Exception as e:
                logger.error(f"Slack notification error: {str(e)}")
                results["channels"]["slack"] = {
                    "success": False,
                    "error": str(e)
                }

        return results

    async def send_validation_failure_alert(
        self,
        content_id: str,
        validation_results: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Send alert for validation failures"""
        failed_checks = validation_results.get("summary", {}).get("failed", 0)
        warning_checks = validation_results.get("summary", {}).get("warnings", 0)

        if failed_checks > 0:
            severity = AlertSeverity.HIGH if failed_checks > 3 else AlertSeverity.MEDIUM
            alert = Alert(
                alert_type=AlertType.VALIDATION_FAILURE,
                severity=severity,
                title=f"Validation Failure - Content {content_id}",
                message=f"Content validation failed with {failed_checks} failed checks and {warning_checks} warnings",
                content_id=content_id,
                details={
                    "failed_checks": failed_checks,
                    "warning_checks": warning_checks,
                    "overall_status": validation_results.get("overall_status"),
                    "validation_timestamp": validation_results.get("timestamp")
                }
            )
            return await self.send_alert(alert)

        return {"sent": False, "reason": "no_failures"}

    async def send_segment_failure_alert(
        self,
        content_id: str,
        segment_id: str,
        error_message: str,
        retry_count: int = 0
    ) -> Dict[str, Any]:
        """Send alert for segment failures"""
        severity = AlertSeverity.HIGH if retry_count >= 2 else AlertSeverity.MEDIUM

        alert = Alert(
            alert_type=AlertType.SEGMENT_FAILURE,
            severity=severity,
            title=f"Segment Failure - {segment_id}",
            message=f"Segment {segment_id} failed after {retry_count} retries: {error_message}",
            content_id=content_id,
            details={
                "segment_id": segment_id,
                "error_message": error_message,
                "retry_count": retry_count
            }
        )

        return await self.send_alert(alert)

    async def send_latency_warning(
        self,
        content_id: str,
        average_latency: float,
        threshold: float
    ) -> Dict[str, Any]:
        """Send alert for high latency"""
        severity = AlertSeverity.CRITICAL if average_latency > threshold + 8 else AlertSeverity.HIGH

        alert = Alert(
            alert_type=AlertType.LATENCY_WARNING,
            severity=severity,
            title=f"High Latency Warning - Content {content_id}",
            message=f"Average latency ({average_latency:.2f}s) exceeds threshold ({threshold}s)",
            content_id=content_id,
            details={
                "average_latency": average_latency,
                "threshold": threshold,
                "excess": average_latency - threshold
            }
        )

        return await self.send_alert(alert)

    def get_alert_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get recent alert history"""
        recent_alerts = self.alert_history[-limit:] if limit else self.alert_history
        return [
            {
                "alert_id": alert.alert_id,
                "alert_type": alert.alert_type.value,
                "severity": alert.severity.value,
                "title": alert.title,
                "message": alert.message,
                "content_id": alert.content_id,
                "timestamp": alert.timestamp,
                "details": alert.details
            }
            for alert in recent_alerts
        ]

    def get_alert_stats(self) -> Dict[str, Any]:
        """Get alert statistics"""
        if not self.alert_history:
            return {"total": 0}

        stats = {
            "total": len(self.alert_history),
            "by_severity": {},
            "by_type": {},
            "last_24h": 0
        }

        now = datetime.now()
        for alert in self.alert_history:
            severity = alert.severity.value
            stats["by_severity"][severity] = stats["by_severity"].get(severity, 0) + 1

            alert_type = alert.alert_type.value
            stats["by_type"][alert_type] = stats["by_type"].get(alert_type, 0) + 1

            alert_time = datetime.fromisoformat(alert.timestamp.replace('Z', '+00:00').replace('+00:00', ''))
            if (now - alert_time).total_seconds() < 86400:
                stats["last_24h"] += 1

        return stats

alert_service = AlertService()

async def get_alert_service() -> AlertService:
    """Get alert service instance"""
    return alert_service
