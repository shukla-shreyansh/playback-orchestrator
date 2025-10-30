import asyncio
import json
import logging
import os
import ssl
import time
from datetime import datetime
from typing import Dict, List, Optional, Set
from urllib.parse import urlparse, parse_qs

import aiohttp
import requests
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from services.validation_service import get_validation_service
from services.alert_service import get_alert_service, AlertType, AlertSeverity

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Live Content Playback Orchestrator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ENVIRONMENT = os.environ.get("ENVIRONMENT", "development").lower()

ENVIRONMENT_CONFIGS = {
    "development": {
        "api_url": "https://api.example.com",
        "default_content_ids": ["live-content-1", "dev-content-123"],
        "features": {
            "mock_data": True,
            "debug_mode": True,
            "slack_alerts": False
        }
    },
    "preprod": {
        "api_url": "https://preprod-api.example.com",
        "default_content_ids": ["live-content-1", "preprod-content-456"],
        "features": {
            "mock_data": False,
            "debug_mode": True,
            "slack_alerts": True
        }
    },
    "production": {
        "api_url": "https://api.example.com",
        "default_content_ids": ["live-content-1", "prod-content-789"],
        "features": {
            "mock_data": False,
            "debug_mode": False,
            "slack_alerts": True
        }
    }
}

current_env_config = ENVIRONMENT_CONFIGS.get(ENVIRONMENT, ENVIRONMENT_CONFIGS["development"])

SEGMENT_CHECK_INTERVAL = int(os.environ.get("SEGMENT_CHECK_INTERVAL", "3"))
SLACK_WEBHOOK_URL = os.environ.get("SLACK_WEBHOOK_URL", "")
RETRY_ATTEMPTS = int(os.environ.get("RETRY_ATTEMPTS", "2"))
MAX_SEGMENTS_TO_CHECK = int(os.environ.get("MAX_SEGMENTS_TO_CHECK", "15"))
DISABLE_SSL_VERIFICATION = os.environ.get("DISABLE_SSL_VERIFICATION", "false").lower() == "true"
API_URL = current_env_config["api_url"]

def create_ssl_context():
    """Create SSL context with proper configuration."""
    logger.info(f"DISABLE_SSL_VERIFICATION environment variable: {os.environ.get('DISABLE_SSL_VERIFICATION', 'not set')}")
    logger.info(f"DISABLE_SSL_VERIFICATION parsed value: {DISABLE_SSL_VERIFICATION}")

    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE

    if DISABLE_SSL_VERIFICATION:
        logger.warning("SSL certificate verification is EXPLICITLY DISABLED via environment variable - use only for development/testing")
    else:
        logger.warning("SSL certificate verification is DISABLED due to certificate issues - this is a fallback for problematic SSL certificates")

    return ssl_context

def create_connector():
    """Create aiohttp connector with SSL configuration."""
    ssl_context = create_ssl_context()
    return aiohttp.TCPConnector(ssl=ssl_context, limit=100, limit_per_host=30)

DEFAULT_HEADERS = {
    'sec-ch-ua-platform': '"macOS"',
    'Referer': 'https://www.example.com/',
    'Accept': 'application/json, text/plain, */*',
}

class LiveSegment(BaseModel):
    id: str
    url: str
    status: str = "pending"
    retry_count: int = 0
    last_checked: Optional[str] = None
    error_message: Optional[str] = None
    segment_type: str = "unknown"
    duration: Optional[float] = None
    sequence_number: Optional[int] = None

class LiveContent(BaseModel):
    id: str
    title: str
    content_type: str = "live"
    master_playlist_url: Optional[str] = None
    segments: List[LiveSegment] = []
    overall_status: str = "pending"
    progress: float = 0.0
    last_updated: Optional[str] = None
    is_live: bool = True

class VideoSegment(BaseModel):
    id: str
    url: str
    status: str = "pending"
    retry_count: int = 0
    last_checked: Optional[str] = None
    error_message: Optional[str] = None

class Video(BaseModel):
    id: str
    title: str
    segments: List[VideoSegment]
    overall_status: str = "pending"
    progress: float = 0.0

live_content_store: Dict[str, LiveContent] = {}
videos_store: Dict[str, Video] = {}
active_monitoring_tasks: Set[str] = set()

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Error broadcasting message: {e}")

manager = ConnectionManager()

async def send_slack_alert(content_id: str, segment_id: str, error_message: str):
    """Send an alert to Slack when a segment fails."""
    if not SLACK_WEBHOOK_URL:
        logger.warning("Slack webhook URL not configured. Skipping alert.")
        return

    content = live_content_store.get(content_id)
    if not content:
        return

    payload = {
        "text": f"*Live Content Playback Failure*",
        "blocks": [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Live Content Playback Error*\n*Content:* {content.title} (ID: {content_id})\n*Segment:* {segment_id}\n*Error:* {error_message}"
                }
            },
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                    }
                ]
            }
        ]
    }

    try:
        response = requests.post(
            SLACK_WEBHOOK_URL,
            data=json.dumps(payload),
            headers={"Content-Type": "application/json"}
        )
        if response.status_code != 200:
            logger.error(f"Failed to send Slack alert: {response.text}")
    except Exception as e:
        logger.error(f"Error sending Slack alert: {str(e)}")

async def fetch_content_details(content_id: str) -> Optional[Dict]:
    """Fetch content details from a provider API."""
    url = f"{API_URL}/v1/content/{content_id}"
    params = {
        'kids_safe': 'false',
        'from': '0',
        'to': '9'
    }

    headers = DEFAULT_HEADERS.copy()
    headers.update({
        'session_id': 'example-session-id-12345',
        'device_id': 'example-device-id-67890'
    })

    try:
        connector = create_connector()
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.get(url, params=params, headers=headers, timeout=10) as response:
                if response.status == 200:
                    return await response.json()
                else:
                    logger.error(f"Failed to fetch content details: {response.status}")
                    return None
    except Exception as e:
        logger.error(f"Error fetching content details: {str(e)}")
        return None

async def parse_m3u8_playlist(url: str) -> List[str]:
    """Parse M3U8 playlist and extract segment URLs."""
    try:
        connector = create_connector()
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.get(url, headers=DEFAULT_HEADERS, timeout=10) as response:
                if response.status != 200:
                    return []

                content = await response.text()
                segments = []
                base_url = url.rsplit('/', 1)[0] + '/'

                for line in content.split('\n'):
                    line = line.strip()
                    if line and not line.startswith('#'):
                        if line.startswith('http'):
                            segments.append(line)
                        else:
                            segments.append(base_url + line)

                return segments[:MAX_SEGMENTS_TO_CHECK]
    except Exception as e:
        logger.error(f"Error parsing M3U8 playlist: {str(e)}")
        return []

async def check_segment(content_id: str, segment: LiveSegment) -> bool:
    """Check if a live segment is accessible."""
    segment.status = "checking"
    segment.last_checked = datetime.now().isoformat()

    try:
        connector = create_connector()
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.head(segment.url, headers=DEFAULT_HEADERS, timeout=10) as response:
                if response.status == 200:
                    segment.status = "success"
                    return True
                else:
                    segment.status = "failure"
                    segment.error_message = f"HTTP error: {response.status}"
                    return False
    except Exception as e:
        segment.status = "failure"
        segment.error_message = str(e)
        return False

async def check_video_segment(video_id: str, segment: VideoSegment) -> bool:
    """Check if a video segment is playable."""
    segment.status = "checking"
    segment.last_checked = datetime.now().isoformat()

    try:
        connector = create_connector()
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.head(segment.url, timeout=10) as response:
                if response.status == 200:
                    segment.status = "success"
                    return True
                else:
                    segment.status = "failure"
                    segment.error_message = f"HTTP error: {response.status}"
                    return False
    except Exception as e:
        segment.status = "failure"
        segment.error_message = str(e)
        return False

async def monitor_live_content(content_id: str):
    """Continuously monitor live content segments."""
    if content_id in active_monitoring_tasks:
        logger.info(f"Already monitoring content: {content_id}")
        return

    active_monitoring_tasks.add(content_id)
    logger.info(f"Starting live monitoring for content: {content_id}")

    try:
        while content_id in live_content_store and content_id in active_monitoring_tasks:
            content = live_content_store[content_id]
            content.overall_status = "live"
            content.last_updated = datetime.now().isoformat()

            total_segments = len(content.segments)
            if total_segments > 0:
                successful_segments = 0

                for segment in content.segments:
                    success = await check_segment(content_id, segment)

                    if not success and segment.retry_count < RETRY_ATTEMPTS:
                        segment.retry_count += 1
                        logger.info(f"Retrying segment {segment.id} (attempt {segment.retry_count})")
                        success = await check_segment(content_id, segment)

                    if success:
                        successful_segments += 1
                    else:
                        await send_slack_alert(content_id, segment.id, segment.error_message or "Unknown error")

                    await manager.broadcast({"type": "content_update", "content": content.dict()})
                    await asyncio.sleep(1)

                content.progress = (successful_segments / total_segments) * 100 if total_segments > 0 else 0

            if content.master_playlist_url:
                try:
                    new_segments = await parse_m3u8_playlist(content.master_playlist_url)
                    if new_segments:
                        existing_urls = {seg.url for seg in content.segments}
                        for i, segment_url in enumerate(new_segments):
                            if segment_url not in existing_urls:
                                new_segment = LiveSegment(
                                    id=f"seg_{len(content.segments) + i}",
                                    url=segment_url,
                                    segment_type="media"
                                )
                                content.segments.append(new_segment)
                except Exception as e:
                    logger.error(f"Error refreshing playlist: {str(e)}")

            await manager.broadcast({"type": "content_update", "content": content.dict()})
            await asyncio.sleep(SEGMENT_CHECK_INTERVAL)

    except Exception as e:
        logger.error(f"Error in live monitoring: {str(e)}")
    finally:
        active_monitoring_tasks.discard(content_id)
        logger.info(f"Stopped monitoring content: {content_id}")

async def monitor_live_content_enhanced(content_id: str):
    """Enhanced monitoring with validation and advanced alerting."""
    if content_id in active_monitoring_tasks:
        logger.info(f"Already monitoring content: {content_id}")
        return

    active_monitoring_tasks.add(content_id)
    logger.info(f"Starting enhanced live monitoring for content: {content_id}")

    validation_interval = 60
    last_validation = 0

    try:
        alert_service = await get_alert_service()

        while content_id in live_content_store and content_id in active_monitoring_tasks:
            content = live_content_store[content_id]
            content.overall_status = "live"
            content.last_updated = datetime.now().isoformat()

            total_segments = len(content.segments)
            if total_segments > 0:
                successful_segments = 0
                failed_segments = []
                latencies = []

                for segment in content.segments:
                    start_time = datetime.now()
                    success = await check_segment(content_id, segment)
                    end_time = datetime.now()

                    latency = (end_time - start_time).total_seconds()
                    latencies.append(latency)

                    if not success and segment.retry_count < RETRY_ATTEMPTS:
                        segment.retry_count += 1
                        logger.info(f"Retrying segment {segment.id} (attempt {segment.retry_count})")
                        success = await check_segment(content_id, segment)

                    if success:
                        successful_segments += 1
                    else:
                        failed_segments.append(segment)
                        logger.warning(f"Segment failure detected: {segment.id} for content {content_id}")
                        await alert_service.send_segment_failure_alert(
                            content_id, segment.id, segment.error_message or "Unknown error", segment.retry_count
                        )

                    await manager.broadcast({"type": "content_update", "content": content.dict()})
                    await asyncio.sleep(1)

                content.progress = (successful_segments / total_segments) * 100 if total_segments > 0 else 0

                if latencies:
                    avg_latency = sum(latencies) / len(latencies)
                    if avg_latency > 4:
                        logger.warning(f"High latency detected: {avg_latency:.2f}s for content {content_id}")
                        await alert_service.send_latency_warning(content_id, avg_latency, 4)

                failure_rate = len(failed_segments) / total_segments if total_segments > 0 else 0
                if failure_rate > 0.3:
                    from services.alert_service import Alert, AlertType, AlertSeverity
                    continuity_alert = Alert(
                        alert_type=AlertType.CONTINUITY_FAILURE,
                        severity=AlertSeverity.CRITICAL,
                        title=f"Stream Continuity Failure - Content {content_id}",
                        message=f"High segment failure rate: {failure_rate:.1%} ({len(failed_segments)}/{total_segments} segments failed)",
                        content_id=content_id,
                        details={
                            "failure_rate": f"{failure_rate:.1%}",
                            "failed_segments": len(failed_segments),
                            "total_segments": total_segments,
                            "failed_segment_ids": [seg.id for seg in failed_segments[:5]]
                        }
                    )
                    logger.critical(f"Stream continuity failure: {failure_rate:.1%} failure rate for content {content_id}")
                    await alert_service.send_alert(continuity_alert)

            if content.master_playlist_url:
                try:
                    new_segments = await parse_m3u8_playlist(content.master_playlist_url)
                    if new_segments:
                        existing_urls = {seg.url for seg in content.segments}
                        new_segment_urls = set(new_segments)

                        content.segments = [seg for seg in content.segments if seg.url in new_segment_urls]

                        for i, segment_url in enumerate(new_segments):
                            if segment_url not in existing_urls:
                                new_segment = LiveSegment(
                                    id=f"seg_{int(datetime.now().timestamp())}_{i}",
                                    url=segment_url,
                                    segment_type="media",
                                    sequence_number=i
                                )
                                content.segments.append(new_segment)

                        logger.info(f"Updated segments for {content_id}: {len(content.segments)} total")

                except Exception as e:
                    logger.error(f"Error refreshing playlist: {str(e)}")
                    from services.alert_service import Alert, AlertType, AlertSeverity
                    manifest_alert = Alert(
                        alert_type=AlertType.MANIFEST_ERROR,
                        severity=AlertSeverity.HIGH,
                        title=f"Manifest Refresh Error - Content {content_id}",
                        message=f"Failed to refresh manifest playlist: {str(e)}",
                        content_id=content_id,
                        details={
                            "manifest_url": content.master_playlist_url,
                            "error": str(e)
                        }
                    )
                    await alert_service.send_alert(manifest_alert)

            current_time = time.time()
            if current_time - last_validation > validation_interval:
                try:
                    validation_service = await get_validation_service()
                    results = await validation_service.validate_content({"content_id": content_id})

                    if results.get("overall_status") in ["failed", "error"]:
                        logger.warning(f"Validation failure detected for content {content_id}")
                        await alert_service.send_validation_failure_alert(content_id, results)

                    last_validation = current_time
                    logger.info(f"Validation completed for {content_id}: {results.get('overall_status')}")

                except Exception as e:
                    logger.error(f"Error during validation: {str(e)}")
                    from services.alert_service import Alert, AlertType, AlertSeverity
                    service_alert = Alert(
                        alert_type=AlertType.SERVICE_ERROR,
                        severity=AlertSeverity.HIGH,
                        title=f"Validation Service Error - Content {content_id}",
                        message=f"Validation service encountered an error: {str(e)}",
                        content_id=content_id,
                        details={
                            "error": str(e),
                            "service": "validation"
                        }
                    )
                    await alert_service.send_alert(service_alert)

            await manager.broadcast({"type": "content_update", "content": content.dict()})
            await asyncio.sleep(SEGMENT_CHECK_INTERVAL)

    except Exception as e:
        logger.error(f"Error in enhanced live monitoring: {str(e)}")
        try:
            alert_service = await get_alert_service()
            from services.alert_service import Alert, AlertType, AlertSeverity
            critical_alert = Alert(
                alert_type=AlertType.SERVICE_ERROR,
                severity=AlertSeverity.CRITICAL,
                title=f"Monitoring Service Failure - Content {content_id}",
                message=f"Enhanced monitoring service crashed: {str(e)}",
                content_id=content_id,
                details={
                    "error": str(e),
                    "service": "enhanced_monitoring"
                }
            )
            await alert_service.send_alert(critical_alert)
        except Exception as alert_error:
            logger.error(f"Failed to send critical alert: {str(alert_error)}")
    finally:
        active_monitoring_tasks.discard(content_id)
        logger.info(f"Stopped enhanced monitoring content: {content_id}")

async def process_video_segments(video_id: str):
    """Process all segments of a video."""
    video = videos_store.get(video_id)
    if not video:
        return

    video.overall_status = "in_progress"
    await manager.broadcast({"type": "video_update", "video": video.dict()})

    total_segments = len(video.segments)
    completed_segments = 0

    for segment in video.segments:
        success = await check_video_segment(video_id, segment)

        if not success and segment.retry_count < RETRY_ATTEMPTS:
            segment.retry_count += 1
            logger.info(f"Retrying segment {segment.id} (attempt {segment.retry_count})")
            success = await check_video_segment(video_id, segment)

        if success:
            completed_segments += 1
        else:
            await send_slack_alert(video_id, segment.id, segment.error_message or "Unknown error")

        video.progress = (completed_segments / total_segments) * 100
        await manager.broadcast({"type": "video_update", "video": video.dict()})
        await asyncio.sleep(SEGMENT_CHECK_INTERVAL)

    failures = [s for s in video.segments if s.status == "failure"]
    video.overall_status = "failed" if failures else "completed"
    await manager.broadcast({"type": "video_update", "video": video.dict()})

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            try:
                command = json.loads(data)
                if command.get("action") == "refresh":
                    for content_id, content in live_content_store.items():
                        await websocket.send_json({"type": "content_update", "content": content.dict()})
                    for video_id, video in videos_store.items():
                        await websocket.send_json({"type": "video_update", "video": video.dict()})
            except Exception as e:
                logger.error(f"Error processing WebSocket command: {e}")
    except WebSocketDisconnect:
        manager.disconnect(websocket)

@app.get("/api/live-content", response_model=List[LiveContent])
async def get_live_content():
    """Get all live content being monitored."""
    return list(live_content_store.values())

@app.get("/api/live-content/{content_id}", response_model=Optional[LiveContent])
async def get_live_content_by_id(content_id: str):
    """Get specific live content by ID."""
    return live_content_store.get(content_id)

@app.post("/api/live-content/add")
async def add_live_content(
    content_id: str,
    master_playlist_url: Optional[str] = None,
    background_tasks: BackgroundTasks = None
):
    """Add live content for monitoring."""
    try:
        content_details = await fetch_content_details(content_id)
        title = f"Live Content {content_id}"

        if content_details:
            # Use a generic way to find a title, e.g., 'title' or 'name' key
            title = content_details.get('title', content_details.get('name', title))

        content = LiveContent(
            id=content_id,
            title=title,
            master_playlist_url=master_playlist_url,
            is_live=True
        )

        if master_playlist_url:
            segments_urls = await parse_m3u8_playlist(master_playlist_url)
            for i, segment_url in enumerate(segments_urls):
                segment = LiveSegment(
                    id=f"seg_{i}",
                    url=segment_url,
                    segment_type="media"
                )
                content.segments.append(segment)

        live_content_store[content_id] = content

        if background_tasks:
            background_tasks.add_task(monitor_live_content, content_id)
        else:
            asyncio.create_task(monitor_live_content(content_id))

        return {"message": f"Added live content: {content_id}", "content": content.dict()}

    except Exception as e:
        logger.error(f"Error adding live content: {str(e)}")
        return {"error": f"Failed to add live content: {str(e)}"}

@app.post("/api/live-content/stop/{content_id}")
async def stop_monitoring(content_id: str):
    """Stop monitoring a live content."""
    if content_id in active_monitoring_tasks:
        active_monitoring_tasks.discard(content_id)
        if content_id in live_content_store:
            del live_content_store[content_id]
        return {"message": f"Stopped monitoring: {content_id}"}
    return {"message": f"Content {content_id} was not being monitored"}

@app.post("/api/live-content/check-segments")
async def check_live_segments(
    master_playlist_url: str,
    background_tasks: BackgroundTasks
):
    """Check segments from a master playlist URL."""
    try:
        content_id = f"temp_{int(datetime.now().timestamp())}"

        variant_urls = await parse_m3u8_playlist(master_playlist_url)

        if not variant_urls:
            return {"error": "No variant playlists found in master playlist"}

        first_variant_url = variant_urls[0]
        segment_urls = await parse_m3u8_playlist(first_variant_url)

        segments = []
        for i, segment_url in enumerate(segment_urls):
            segment = LiveSegment(
                id=f"seg_{i}",
                url=segment_url,
                segment_type="media"
            )
            segments.append(segment)

        content = LiveContent(
            id=content_id,
            title="Live Stream Check",
            master_playlist_url=master_playlist_url,
            segments=segments,
            is_live=True
        )

        live_content_store[content_id] = content
        background_tasks.add_task(monitor_live_content, content_id)

        return {
            "message": "Started checking live segments",
            "content_id": content_id,
            "segments_found": len(segments)
        }

    except Exception as e:
        logger.error(f"Error checking live segments: {str(e)}")
        return {"error": f"Failed to check segments: {str(e)}"}

@app.get("/api/videos", response_model=List[Video])
async def get_videos():
    """Get all videos being monitored."""
    return list(videos_store.values())

@app.get("/api/videos/{video_id}", response_model=Optional[Video])
async def get_video(video_id: str):
    """Get a specific video by ID."""
    return videos_store.get(video_id)

@app.post("/api/videos/check")
async def check_video(video_id: str):
    """Manually trigger a check for a specific video."""
    if video_id not in videos_store:
        return {"error": "Video not found"}

    asyncio.create_task(process_video_segments(video_id))

    video = videos_store[video_id]
    await manager.broadcast({"type": "video_update", "video": video.dict()})

    return {"message": f"Started checking video: {video_id}"}

@app.post("/api/videos/fetch")
async def fetch_videos():
    """Fetch videos from the API and start monitoring them."""
    try:
        video_data = [
            {
                "id": "video1",
                "title": "Sample Video 1",
                "segments": [
                    "https://example-cdn.com/vod/video1/seg-1.m4s",
                    "https://example-cdn.com/vod/video1/seg-2.m4s"
                ]
            }
        ]

        for video in video_data:
            video_id = video["id"]
            segments = [
                VideoSegment(id=str(i), url=segment_url)
                for i, segment_url in enumerate(video["segments"])
            ]

            videos_store[video_id] = Video(
                id=video_id,
                title=video["title"],
                segments=segments
            )

            asyncio.create_task(process_video_segments(video_id))

        return {"message": f"Fetched {len(video_data)} videos"}
    except Exception as e:
        return {"error": f"Error fetching videos: {str(e)}"}

@app.post("/api/validation/validate-content")
async def validate_content_endpoint(content_id: str):
    """Run comprehensive validation on content."""
    try:
        content = live_content_store.get(content_id)
        if not content:
            return {"success": False, "error": "Content not found"}

        validation_data = {
            "content_id": content_id,
            "segments": [{"url": seg.url} for seg in content.segments],
            "playback_urls": {},
            "metadata": {}
        }

        validation_service = await get_validation_service()
        results = await validation_service.validate_content(validation_data)

        alert_service = await get_alert_service()
        await alert_service.send_validation_failure_alert(content_id, results)

        return {"success": True, "validation_results": results}

    except Exception as e:
        logger.error(f"Error validating content: {str(e)}")
        return {"success": False, "error": str(e)}

@app.post("/api/validation/validate-manifest")
async def validate_manifest_endpoint(manifest_url: str, manifest_type: str = "hls"):
    """Validate a specific manifest URL."""
    try:
        validation_service = await get_validation_service()

        if manifest_type.lower() == "hls":
            async with validation_service.manifest_validator as validator:
                results = await validator.validate_hls_manifest(manifest_url)
        elif manifest_type.lower() == "dash":
            async with validation_service.manifest_validator as validator:
                results = await validator.validate_dash_manifest(manifest_url)
        else:
            return {"success": False, "error": "Invalid manifest type. Use 'hls' or 'dash'"}

        results_dict = [
            {
                "check_type": result.check_type,
                "status": result.status,
                "message": result.message,
                "details": result.details,
                "timestamp": result.timestamp
            }
            for result in results
        ]

        return {"success": True, "validation_results": results_dict}

    except Exception as e:
        logger.error(f"Error validating manifest: {str(e)}")
        return {"success": False, "error": str(e)}

@app.post("/api/validation/validate-segments")
async def validate_segments_endpoint(segments: List[str], target_latency: int = 4):
    """Validate segment continuity and latency."""
    try:
        validation_service = await get_validation_service()

        async with validation_service.segment_validator as validator:
            results = await validator.validate_segment_continuity(segments, target_latency)

        results_dict = [
            {
                "check_type": result.check_type,
                "status": result.status,
                "message": result.message,
                "details": result.details,
                "timestamp": result.timestamp
            }
            for result in results
        ]

        return {"success": True, "validation_results": results_dict}

    except Exception as e:
        logger.error(f"Error validating segments: {str(e)}")
        return {"success": False, "error": str(e)}

@app.get("/api/alerts/history")
async def get_alert_history(limit: int = 50):
    """Get alert history."""
    try:
        alert_service = await get_alert_service()
        history = alert_service.get_alert_history(limit)
        return {"success": True, "alerts": history}
    except Exception as e:
        logger.error(f"Error getting alert history: {str(e)}")
        return {"success": False, "error": str(e)}

@app.get("/api/alerts/stats")
async def get_alert_stats():
    """Get alert statistics."""
    try:
        alert_service = await get_alert_service()
        stats = alert_service.get_alert_stats()
        return {"success": True, "stats": stats}
    except Exception as e:
        logger.error(f"Error getting alert stats: {str(e)}")
        return {"success": False, "error": str(e)}

@app.post("/api/alerts/test")
async def test_alert_system(alert_type: str = "test", severity: str = "medium"):
    """Test the alert system."""
    try:
        from services.alert_service import Alert, AlertType, AlertSeverity

        alert_type_enum = AlertType.SERVICE_ERROR
        severity_enum = AlertSeverity.MEDIUM

        try:
            alert_type_enum = AlertType(alert_type.lower())
        except ValueError:
            pass

        try:
            severity_enum = AlertSeverity(severity.lower())
        except ValueError:
            pass

        alert = Alert(
            alert_type=alert_type_enum,
            severity=severity_enum,
            title="Test Alert",
            message="This is a test alert from the Playback Orchestrator",
            content_id="test-content-123",
            details={"test": True, "timestamp": datetime.now().isoformat()}
        )

        alert_service = await get_alert_service()
        result = await alert_service.send_alert(alert)

        return {"success": True, "alert_result": result}

    except Exception as e:
        logger.error(f"Error testing alert system: {str(e)}")
        return {"success": False, "error": str(e)}

@app.get("/api/config")
async def get_configuration():
    """Get current environment configuration."""
    return {
        "environment": ENVIRONMENT,
        "name": current_env_config.get("name", ENVIRONMENT.title()),
        "api_url": API_URL,
        "default_content_ids": current_env_config["default_content_ids"],
        "features": current_env_config["features"],
        "runtime_config": {
            "segment_check_interval": SEGMENT_CHECK_INTERVAL,
            "retry_attempts": RETRY_ATTEMPTS,
            "max_segments_to_check": MAX_SEGMENTS_TO_CHECK,
            "slack_alerts_enabled": bool(SLACK_WEBHOOK_URL)
        }
    }

@app.get("/api/health")
async def health_check():
    """Simple health check endpoint to verify the service is running."""
    return {"status": "ok"}

@app.get("/")
async def root():
    return {
        "message": "Live Content Playback Orchestrator",
        "version": "2.0",
        "environment": ENVIRONMENT,
        "endpoints": {
            "live_content": "/api/live-content",
            "add_content": "/api/live-content/add",
            "check_segments": "/api/live-content/check-segments",
            "config": "/api/config",
            "legacy_videos": "/api/videos",
            "websocket": "/ws",
            "docs": "/docs"
        },
        "configuration": {
            "segment_check_interval": SEGMENT_CHECK_INTERVAL,
            "retry_attempts": RETRY_ATTEMPTS,
            "max_segments_to_check": MAX_SEGMENTS_TO_CHECK
        }
    }

@app.on_event("startup")
async def startup_event():
    """Initialize the application with some mock data."""
    logger.info("Live Content Playback Orchestrator starting up...")
    logger.info(f"Configuration: Check interval={SEGMENT_CHECK_INTERVAL}s, Retry attempts={RETRY_ATTEMPTS}, Max segments={MAX_SEGMENTS_TO_CHECK}")

    await asyncio.sleep(2)

    mock_content = LiveContent(
        id="live-content-1",
        title="Example Live Stream",
        segments=[
            LiveSegment(id="seg1", url="https://example-cdn.com/live/stream1/audio/seg-1.m4s"),
            LiveSegment(id="seg2", url="https://example-cdn.com/live/stream1/audio/seg-2.m4s"),
            LiveSegment(id="seg3", url="https://example-cdn.com/live/stream1/video/seg-1.m4s"),
            LiveSegment(id="seg4", url="invalid-url"),
        ]
    )

    live_content_store["live-content-1"] = mock_content
    logger.info("Mock live content initialized")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
