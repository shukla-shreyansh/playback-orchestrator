import asyncio
import logging
import re
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Any, Tuple
import aiohttp
from datetime import datetime, timedelta
from urllib.parse import urljoin, urlparse

logger = logging.getLogger(__name__)

class ValidationResult:
    def __init__(self, check_type: str, status: str, message: str, details: Dict = None):
        self.check_type = check_type
        self.status = status
        self.message = message
        self.details = details or {}
        self.timestamp = datetime.now().isoformat()

class ManifestValidator:
    def __init__(self):
        self.session = None
        
    async def __aenter__(self):
        connector = aiohttp.TCPConnector(ssl=False)
        self.session = aiohttp.ClientSession(connector=connector)
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
    
    async def validate_hls_manifest(self, manifest_url: str) -> List[ValidationResult]:
        """Validate HLS manifest integrity"""
        results = []
        
        try:
            if not self.session:
                connector = aiohttp.TCPConnector(ssl=False)
                self.session = aiohttp.ClientSession(connector=connector)
            
            async with self.session.get(manifest_url, timeout=10) as response:
                if response.status != 200:
                    results.append(ValidationResult(
                        "hls_manifest_access",
                        "fail",
                        f"Cannot access manifest: HTTP {response.status}",
                        {"url": manifest_url, "status_code": response.status}
                    ))
                    return results
                
                content = await response.text()
                results.extend(self._validate_hls_content(content, manifest_url))
                
        except Exception as e:
            results.append(ValidationResult(
                "hls_manifest_access",
                "fail",
                f"Error accessing manifest: {str(e)}",
                {"url": manifest_url, "error": str(e)}
            ))
        
        return results
    
    def _validate_hls_content(self, content: str, base_url: str) -> List[ValidationResult]:
        results = []
        lines = content.strip().split('\n')
        
        if not lines or not lines[0].startswith('#EXTM3U'):
            results.append(ValidationResult(
                "hls_format",
                "fail",
                "Missing required #EXTM3U header",
                {"first_line": lines[0] if lines else "empty"}
            ))
        else:
            results.append(ValidationResult(
                "hls_format",
                "pass",
                "Valid HLS format header found"
            ))
        
        version_line = next((line for line in lines if line.startswith('#EXT-X-VERSION')), None)
        if version_line:
            try:
                version = int(version_line.split(':')[1])
                if version > 7:
                    results.append(ValidationResult(
                        "hls_version",
                        "warning",
                        f"High HLS version detected: {version}",
                        {"version": version}
                    ))
                else:
                    results.append(ValidationResult(
                        "hls_version",
                        "pass",
                        f"Compatible HLS version: {version}",
                        {"version": version}
                    ))
            except (IndexError, ValueError):
                results.append(ValidationResult(
                    "hls_version",
                    "warning",
                    "Invalid version format",
                    {"version_line": version_line}
                ))
        
        target_duration_line = next((line for line in lines if line.startswith('#EXT-X-TARGETDURATION')), None)
        if target_duration_line:
            try:
                target_duration = int(target_duration_line.split(':')[1])
                results.append(ValidationResult(
                    "hls_target_duration",
                    "pass",
                    f"Target duration: {target_duration}s",
                    {"target_duration": target_duration}
                ))
            except (IndexError, ValueError):
                results.append(ValidationResult(
                    "hls_target_duration",
                    "fail",
                    "Invalid target duration format",
                    {"target_duration_line": target_duration_line}
                ))
        
        segment_count = 0
        extinf_count = 0
        
        for i, line in enumerate(lines):
            if line.startswith('#EXTINF'):
                extinf_count += 1
                if not re.match(r'#EXTINF:\d+(\.\d+)?,', line):
                    results.append(ValidationResult(
                        "hls_extinf_format",
                        "warning",
                        f"Invalid EXTINF format at line {i+1}",
                        {"line": line, "line_number": i+1}
                    ))
            elif line and not line.startswith('#'):
                segment_count += 1
        
        if extinf_count != segment_count:
            results.append(ValidationResult(
                "hls_segment_consistency",
                "fail",
                f"EXTINF count ({extinf_count}) doesn't match segment count ({segment_count})",
                {"extinf_count": extinf_count, "segment_count": segment_count}
            ))
        else:
            results.append(ValidationResult(
                "hls_segment_consistency",
                "pass",
                f"Segment consistency validated: {segment_count} segments",
                {"segment_count": segment_count}
            ))
        
        results.extend(self._check_hls_ad_markers(lines))
        
        return results
    
    def _check_hls_ad_markers(self, lines: List[str]) -> List[ValidationResult]:
        results = []
        cue_out_count = 0
        cue_in_count = 0
        
        for line in lines:
            if line.startswith('#EXT-X-CUE-OUT'):
                cue_out_count += 1
            elif line.startswith('#EXT-X-CUE-IN'):
                cue_in_count += 1
        
        if cue_out_count > 0 or cue_in_count > 0:
            if cue_out_count == cue_in_count:
                results.append(ValidationResult(
                    "hls_ad_markers",
                    "pass",
                    f"Ad markers balanced: {cue_out_count} CUE-OUT, {cue_in_count} CUE-IN",
                    {"cue_out_count": cue_out_count, "cue_in_count": cue_in_count}
                ))
            else:
                results.append(ValidationResult(
                    "hls_ad_markers",
                    "warning",
                    f"Unbalanced ad markers: {cue_out_count} CUE-OUT, {cue_in_count} CUE-IN",
                    {"cue_out_count": cue_out_count, "cue_in_count": cue_in_count}
                ))
        else:
            results.append(ValidationResult(
                "hls_ad_markers",
                "pass",
                "No ad markers found",
                {"cue_out_count": 0, "cue_in_count": 0}
            ))
        
        return results
    
    async def validate_dash_manifest(self, manifest_url: str) -> List[ValidationResult]:
        """Validate DASH manifest integrity"""
        results = []
        
        try:
            if not self.session:
                connector = aiohttp.TCPConnector(ssl=False)
                self.session = aiohttp.ClientSession(connector=connector)
            
            async with self.session.get(manifest_url, timeout=10) as response:
                if response.status != 200:
                    results.append(ValidationResult(
                        "dash_manifest_access",
                        "fail",
                        f"Cannot access manifest: HTTP {response.status}",
                        {"url": manifest_url, "status_code": response.status}
                    ))
                    return results
                
                content = await response.text()
                results.extend(self._validate_dash_content(content, manifest_url))
                
        except Exception as e:
            results.append(ValidationResult(
                "dash_manifest_access",
                "fail",
                f"Error accessing manifest: {str(e)}",
                {"url": manifest_url, "error": str(e)}
            ))
        
        return results
    
    def _validate_dash_content(self, content: str, base_url: str) -> List[ValidationResult]:
        results = []
        
        try:
            root = ET.fromstring(content)
            
            if root.tag.endswith('MPD'):
                results.append(ValidationResult(
                    "dash_format",
                    "pass",
                    "Valid DASH MPD format"
                ))
            else:
                results.append(ValidationResult(
                    "dash_format",
                    "fail",
                    f"Invalid root element: {root.tag}",
                    {"root_tag": root.tag}
                ))
                return results
            
            required_attrs = ['profiles', 'type']
            for attr in required_attrs:
                if attr in root.attrib:
                    results.append(ValidationResult(
                        f"dash_{attr}",
                        "pass",
                        f"Required attribute '{attr}' found: {root.attrib[attr]}",
                        {attr: root.attrib[attr]}
                    ))
                else:
                    results.append(ValidationResult(
                        f"dash_{attr}",
                        "warning",
                        f"Missing recommended attribute: {attr}"
                    ))
            
            periods = root.findall('.//{urn:mpeg:dash:schema:mpd:2011}Period')
            if periods:
                results.append(ValidationResult(
                    "dash_periods",
                    "pass",
                    f"Found {len(periods)} period(s)",
                    {"period_count": len(periods)}
                ))
                
                for i, period in enumerate(periods):
                    adaptation_sets = period.findall('.//{urn:mpeg:dash:schema:mpd:2011}AdaptationSet')
                    if adaptation_sets:
                        results.append(ValidationResult(
                            f"dash_adaptation_sets_period_{i}",
                            "pass",
                            f"Period {i}: {len(adaptation_sets)} adaptation set(s)",
                            {"period": i, "adaptation_set_count": len(adaptation_sets)}
                        ))
                    else:
                        results.append(ValidationResult(
                            f"dash_adaptation_sets_period_{i}",
                            "fail",
                            f"Period {i}: No adaptation sets found",
                            {"period": i}
                        ))
            else:
                results.append(ValidationResult(
                    "dash_periods",
                    "fail",
                    "No periods found in manifest"
                ))
            
            event_streams = root.findall('.//{urn:mpeg:dash:schema:mpd:2011}EventStream')
            if event_streams:
                results.append(ValidationResult(
                    "dash_event_streams",
                    "pass",
                    f"Found {len(event_streams)} event stream(s)",
                    {"event_stream_count": len(event_streams)}
                ))
            else:
                results.append(ValidationResult(
                    "dash_event_streams",
                    "pass",
                    "No event streams found",
                    {"event_stream_count": 0}
                ))
            
        except ET.ParseError as e:
            results.append(ValidationResult(
                "dash_xml_parse",
                "fail",
                f"XML parsing error: {str(e)}",
                {"error": str(e)}
            ))
        except Exception as e:
            results.append(ValidationResult(
                "dash_validation",
                "fail",
                f"Validation error: {str(e)}",
                {"error": str(e)}
            ))
        
        return results

class SegmentValidator:
    def __init__(self):
        self.session = None
        
    async def __aenter__(self):
        connector = aiohttp.TCPConnector(ssl=False)
        self.session = aiohttp.ClientSession(connector=connector)
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
    
    async def validate_segment_continuity(self, segments: List[str], target_latency: int = 4) -> List[ValidationResult]:
        """Validate segment continuity and latency"""
        results = []
        
        if not segments:
            results.append(ValidationResult(
                "segment_continuity",
                "fail",
                "No segments provided for validation"
            ))
            return results
        
        accessible_segments = 0
        failed_segments = []
        latencies = []
        
        for i, segment_url in enumerate(segments):
            try:
                start_time = datetime.now()
                
                if not self.session:
                    connector = aiohttp.TCPConnector(ssl=False)
                    self.session = aiohttp.ClientSession(connector=connector)
                
                async with self.session.head(segment_url, timeout=10) as response:
                    end_time = datetime.now()
                    latency = (end_time - start_time).total_seconds()
                    latencies.append(latency)
                    
                    if response.status == 200:
                        accessible_segments += 1
                        
                        if latency > target_latency + 4:
                            results.append(ValidationResult(
                                f"segment_latency_{i}",
                                "warning",
                                f"High latency for segment {i}: {latency:.2f}s",
                                {"segment_index": i, "latency": latency, "threshold": target_latency + 4}
                            ))
                        elif latency > target_latency + 8:
                            results.append(ValidationResult(
                                f"segment_latency_{i}",
                                "fail",
                                f"Critical latency for segment {i}: {latency:.2f}s",
                                {"segment_index": i, "latency": latency, "threshold": target_latency + 8}
                            ))
                    else:
                        failed_segments.append({"index": i, "url": segment_url, "status": response.status})
                        
            except Exception as e:
                failed_segments.append({"index": i, "url": segment_url, "error": str(e)})
        
        continuity_rate = (accessible_segments / len(segments)) * 100
        if continuity_rate >= 95:
            results.append(ValidationResult(
                "segment_continuity",
                "pass",
                f"Good segment continuity: {continuity_rate:.1f}% ({accessible_segments}/{len(segments)})",
                {"continuity_rate": continuity_rate, "accessible": accessible_segments, "total": len(segments)}
            ))
        elif continuity_rate >= 80:
            results.append(ValidationResult(
                "segment_continuity",
                "warning",
                f"Moderate segment continuity: {continuity_rate:.1f}% ({accessible_segments}/{len(segments)})",
                {"continuity_rate": continuity_rate, "accessible": accessible_segments, "total": len(segments)}
            ))
        else:
            results.append(ValidationResult(
                "segment_continuity",
                "fail",
                f"Poor segment continuity: {continuity_rate:.1f}% ({accessible_segments}/{len(segments)})",
                {"continuity_rate": continuity_rate, "accessible": accessible_segments, "total": len(segments)}
            ))
        
        if latencies:
            avg_latency = sum(latencies) / len(latencies)
            if avg_latency <= target_latency:
                results.append(ValidationResult(
                    "average_latency",
                    "pass",
                    f"Good average latency: {avg_latency:.2f}s",
                    {"average_latency": avg_latency, "target": target_latency}
                ))
            elif avg_latency <= target_latency + 4:
                results.append(ValidationResult(
                    "average_latency",
                    "warning",
                    f"Moderate average latency: {avg_latency:.2f}s",
                    {"average_latency": avg_latency, "target": target_latency}
                ))
            else:
                results.append(ValidationResult(
                    "average_latency",
                    "fail",
                    f"High average latency: {avg_latency:.2f}s",
                    {"average_latency": avg_latency, "target": target_latency}
                ))
        
        if failed_segments:
            results.append(ValidationResult(
                "failed_segments",
                "fail" if len(failed_segments) > len(segments) * 0.2 else "warning",
                f"{len(failed_segments)} segment(s) failed validation",
                {"failed_segments": failed_segments}
            ))
        
        return results

class ValidationService:
    def __init__(self):
        self.manifest_validator = ManifestValidator()
        self.segment_validator = SegmentValidator()
    
    async def validate_content(self, content_data: Dict[str, Any]) -> Dict[str, Any]:
        """Perform comprehensive validation on content"""
        validation_results = {
            "content_id": content_data.get("content_id"),
            "timestamp": datetime.now().isoformat(),
            "results": [],
            "summary": {
                "total_checks": 0,
                "passed": 0,
                "warnings": 0,
                "failed": 0
            }
        }
        
        try:
            if content_data.get("playback_urls", {}).get("hls", {}).get("master"):
                hls_url = content_data["playback_urls"]["hls"]["master"]
                async with self.manifest_validator as validator:
                    hls_results = await validator.validate_hls_manifest(hls_url)
                    validation_results["results"].extend(hls_results)
            
            if content_data.get("playback_urls", {}).get("dash", {}).get("manifest"):
                dash_url = content_data["playback_urls"]["dash"]["manifest"]
                async with self.manifest_validator as validator:
                    dash_results = await validator.validate_dash_manifest(dash_url)
                    validation_results["results"].extend(dash_results)
            
            segments = []
            if content_data.get("segments"):
                segments = [seg.get("url") for seg in content_data["segments"] if seg.get("url")]
            elif content_data.get("playback_urls", {}).get("hls", {}).get("variants"):
                segments = content_data["playback_urls"]["hls"]["variants"][:5]
            
            if segments:
                async with self.segment_validator as validator:
                    segment_results = await validator.validate_segment_continuity(segments)
                    validation_results["results"].extend(segment_results)
            
            for result in validation_results["results"]:
                validation_results["summary"]["total_checks"] += 1
                if result.status == "pass":
                    validation_results["summary"]["passed"] += 1
                elif result.status == "warning":
                    validation_results["summary"]["warnings"] += 1
                elif result.status == "fail":
                    validation_results["summary"]["failed"] += 1
            
            if validation_results["summary"]["failed"] > 0:
                validation_results["overall_status"] = "failed"
            elif validation_results["summary"]["warnings"] > 0:
                validation_results["overall_status"] = "warning"
            else:
                validation_results["overall_status"] = "passed"
            
        except Exception as e:
            logger.error(f"Validation error: {str(e)}")
            validation_results["results"].append(ValidationResult(
                "validation_service",
                "fail",
                f"Service error: {str(e)}",
                {"error": str(e)}
            ))
            validation_results["overall_status"] = "error"
        
        return validation_results

validation_service = ValidationService()

async def get_validation_service() -> ValidationService:
    """Get validation service instance"""
    return validation_service
