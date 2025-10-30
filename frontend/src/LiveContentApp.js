import React, { useState, useEffect, useCallback } from 'react';
import { AlertTriangle, CheckCircle, XCircle, RefreshCw, Clock, Play, Plus, Trash2, Monitor, Tv, Activity } from 'lucide-react';
import './LiveContentApp.css';

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8000';
const WS_BASE_URL = process.env.REACT_APP_WS_BASE_URL || 'ws://localhost:8000';

function LiveContentApp() {
  const [liveContent, setLiveContent] = useState([]);
  const [isConnected, setIsConnected] = useState(false);
  const [socket, setSocket] = useState(null);
  const [contentIds, setContentIds] = useState(['live-content-1']);
  const [masterPlaylistUrl, setMasterPlaylistUrl] = useState('');
  const [isMonitoring, setIsMonitoring] = useState(false);
  const [contentLogs, setContentLogs] = useState({});
  const [bulkMode, setBulkMode] = useState(false);
  const [newContentId, setNewContentId] = useState('');

  const addContentLog = useCallback((contentId, message, type = 'info') => {
    const timestamp = new Date().toLocaleTimeString();
    setContentLogs(prev => ({
      ...prev,
      [contentId]: [...(prev[contentId] || []).slice(-19), { timestamp, message, type }]
    }));
  }, []);

  const addGlobalLog = useCallback((message, type = 'info') => {
    const timestamp = new Date().toLocaleTimeString();
    // Add to all active content logs
    setContentLogs(prev => {
      const updated = { ...prev };
      liveContent.forEach(content => {
        updated[content.id] = [...(updated[content.id] || []).slice(-19), { timestamp, message, type }];
      });
      return updated;
    });
  }, [liveContent]);

  useEffect(() => {
    const connectWebSocket = () => {
      const ws = new WebSocket(`${WS_BASE_URL}/ws`);

      ws.onopen = () => {
        console.log("WebSocket connected");
        setIsConnected(true);
        addGlobalLog("WebSocket connected to orchestrator", "success");
        ws.send(JSON.stringify({ action: "refresh" }));
      };

      ws.onmessage = (event) => {
        const message = JSON.parse(event.data);
        console.log("WebSocket message:", message);

        if (message.type === "content_update") {
          setLiveContent(prev => {
            const existing = prev.find(c => c.id === message.content.id);
            if (existing) {
              return prev.map(c => c.id === message.content.id ? message.content : c);
            } else {
              return [...prev, message.content];
            }
          });

          // Add log for segment status changes
          const content = message.content;
          const failedSegments = content.segments.filter(s => s.status === 'failure');
          if (failedSegments.length > 0) {
            addContentLog(content.id, `${failedSegments.length} segments failed`, "error");
          }
        }
      };

      ws.onerror = (error) => {
        console.log("WebSocket error:", error);
        setIsConnected(false);
        addGlobalLog("WebSocket connection error", "error");
      };

      ws.onclose = () => {
        console.log("WebSocket disconnected");
        setIsConnected(false);
        addGlobalLog("WebSocket disconnected - attempting reconnection", "warning");

        // Reconnect after 3 seconds
        setTimeout(connectWebSocket, 3000);
      };

      setSocket(ws);
    };

    connectWebSocket();

    return () => {
      if (socket) {
        socket.close();
      }
    };
  }, [addGlobalLog]);

  const addContentId = useCallback(() => {
    if (newContentId && !contentIds.includes(newContentId)) {
      setContentIds(prev => [...prev, newContentId]);
      setNewContentId('');
      addGlobalLog(`Added content ID: ${newContentId}`, "info");
    }
  }, [newContentId, contentIds, addGlobalLog]);

  const removeContentId = useCallback((idToRemove) => {
    setContentIds(prev => prev.filter(id => id !== idToRemove));
    addGlobalLog(`Removed content ID: ${idToRemove}`, "info");
    // Clean up logs for removed content
    setContentLogs(prev => {
      const updated = { ...prev };
      delete updated[idToRemove];
      return updated;
    });
  }, [addGlobalLog]);

  const handleAddSingleContent = useCallback(async (contentId) => {
    if (!contentId) {
      addContentLog(contentId || 'unknown', "Content ID is required", "error");
      return;
    }

    setIsMonitoring(true);
    addContentLog(contentId, `Adding content: ${contentId}`, "info");

    try {
      const params = new URLSearchParams({
        content_id: contentId,
        ...(masterPlaylistUrl && { master_playlist_url: masterPlaylistUrl })
      });

      const response = await fetch(`${API_BASE_URL}/api/live-content/add?${params}`, {
        method: 'POST'
      });

      if (response.ok) {
        const result = await response.json();
        addContentLog(contentId, `Successfully added: ${result.message}`, "success");
      } else {
        const error = await response.text();
        addContentLog(contentId, `Failed to add content: ${error}`, "error");
      }
    } catch (err) {
      console.error('Error adding live content:', err);
      addContentLog(contentId, `Network error: ${err.message}`, "error");
    } finally {
      setIsMonitoring(false);
    }
  }, [masterPlaylistUrl, addContentLog]);

  const handleAddAllContent = useCallback(async () => {
    if (contentIds.length === 0) {
      addGlobalLog("No content IDs to add", "error");
      return;
    }

    setIsMonitoring(true);
    addGlobalLog(`Starting bulk add for ${contentIds.length} content IDs`, "info");

    for (const contentId of contentIds) {
      await handleAddSingleContent(contentId);
      // Small delay between requests to avoid overwhelming the server
      await new Promise(resolve => setTimeout(resolve, 500));
    }

    setIsMonitoring(false);
    addGlobalLog(`Bulk add completed for ${contentIds.length} content IDs`, "success");
  }, [contentIds, handleAddSingleContent, addGlobalLog]);

  const handleCheckSegments = useCallback(async () => {
    if (!masterPlaylistUrl) {
      addGlobalLog("Master playlist URL is required", "error");
      return;
    }

    setIsMonitoring(true);
    addGlobalLog("Starting segment availability check...", "info");

    try {
      const response = await fetch(`${API_BASE_URL}/api/live-content/check-segments`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          master_playlist_url: masterPlaylistUrl
        })
      });

      if (response.ok) {
        const result = await response.json();
        addGlobalLog(`Segment check started: ${result.segments_found} segments found`, "success");
      } else {
        const error = await response.text();
        addGlobalLog(`Failed to check segments: ${error}`, "error");
      }
    } catch (err) {
      console.error('Error checking segments:', err);
      addGlobalLog(`Network error: ${err.message}`, "error");
    } finally {
      setIsMonitoring(false);
    }
  }, [masterPlaylistUrl, addGlobalLog]);

  const getSegmentStatusIcon = (status) => {
    switch (status) {
      case 'success': return <CheckCircle className="segment-icon success" />;
      case 'failure': return <XCircle className="segment-icon failure" />;
      case 'checking': return <RefreshCw className="segment-icon checking spin" />;
      case 'pending':
      default: return <Clock className="segment-icon pending" />;
    }
  };

  const getStatusColor = (status) => {
    switch (status) {
      case 'success': return '#10b981';
      case 'failure': return '#ef4444';
      case 'checking': return '#f59e0b';
      case 'pending':
      default: return '#6b7280';
    }
  };

  const stopMonitoring = useCallback(async (contentId) => {
    try {
      const response = await fetch(`${API_BASE_URL}/api/live-content/stop/${contentId}`, {
        method: 'POST'
      });
      if (response.ok) {
        addContentLog(contentId, `Stopped monitoring: ${contentId}`, "info");
        setLiveContent(prev => prev.filter(c => c.id !== contentId));
        // Clean up logs for stopped content after a delay
        setTimeout(() => {
          setContentLogs(prev => {
            const updated = { ...prev };
            delete updated[contentId];
            return updated;
          });
        }, 5000);
      }
    } catch (err) {
      addContentLog(contentId, `Error stopping monitoring: ${err.message}`, "error");
    }
  }, [addContentLog]);

  return (
    <div className="live-content-app">
      <header className="app-header">
        <div className="header-content">
          <div className="logo-section">
            <div className="logo">
              <Tv className="logo-icon" />
              <div className="logo-text">
                <span className="brand-name">Live Content</span>
                <span className="app-name">Playback Orchestrator</span>
              </div>
            </div>
          </div>
          <div className="connection-status">
            <div className={`status-indicator ${isConnected ? 'connected' : 'disconnected'}`}>
              <div className="status-dot"></div>
            </div>
            <span className="status-text">{isConnected ? 'Connected' : 'Disconnected'}</span>
          </div>
        </div>
      </header>

      <div className="control-panel">
        <div className="panel-section">
          <h3>Content Management</h3>

          <div className="content-ids-section">
            <div className="section-header">
              <label>Content IDs</label>
              <button
                onClick={() => setBulkMode(!bulkMode)}
                className={`mode-toggle ${bulkMode ? 'active' : ''}`}
              >
                {bulkMode ? 'Single Mode' : 'Bulk Mode'}
              </button>
            </div>

            <div className="content-ids-list">
              {contentIds.map((id, index) => (
                <div key={index} className="content-id-item">
                  <span className="content-id">{id}</span>
                  <button
                    onClick={() => removeContentId(id)}
                    className="remove-button"
                    title="Remove content ID"
                  >
                    <Trash2 size={14} />
                  </button>
                  {!bulkMode && (
                    <button
                      onClick={() => handleAddSingleContent(id)}
                      disabled={isMonitoring}
                      className="add-single-button"
                      title="Add this content ID"
                    >
                      <Play size={14} />
                    </button>
                  )}
                </div>
              ))}
            </div>

            <div className="add-content-id">
              <input
                type="text"
                value={newContentId}
                onChange={(e) => setNewContentId(e.target.value)}
                placeholder="Enter new content ID"
                onKeyPress={(e) => e.key === 'Enter' && addContentId()}
              />
              <button onClick={addContentId} className="add-button">
                <Plus size={16} />
              </button>
            </div>
          </div>

          <div className="playlist-section">
            <label>Master Playlist URL (Optional)</label>
            <input
              type="text"
              value={masterPlaylistUrl}
              onChange={(e) => setMasterPlaylistUrl(e.target.value)}
              placeholder="https://example-cdn.com/path/to/master.m3u8"
              className="playlist-input"
            />
          </div>

          <div className="action-buttons">
            {bulkMode && (
              <button
                onClick={handleAddAllContent}
                disabled={isMonitoring || contentIds.length === 0}
                className="primary-button bulk-button"
              >
                {isMonitoring ? <RefreshCw className="spin" /> : <Monitor />}
                Monitor All ({contentIds.length})
              </button>
            )}

            <button
              onClick={handleCheckSegments}
              disabled={isMonitoring || !masterPlaylistUrl}
              className="secondary-button"
            >
              {isMonitoring ? <RefreshCw className="spin" /> : <Activity />}
              Check Segments
            </button>
          </div>
        </div>
      </div>

      <div className="main-content">
        <div className="content-monitor">
          {liveContent.length === 0 ? (
            <div className="empty-state">
              <div className="empty-icon">
                <Tv size={64} />
              </div>
              <h3>No Live Content Monitoring</h3>
              <p>Add content IDs to start monitoring live streams</p>
              <div className="quick-actions">
                <button
                  onClick={() => handleAddSingleContent(contentIds[0])}
                  disabled={isMonitoring || contentIds.length === 0}
                  className="quick-start-button"
                >
                  <Play size={16} />
                  Quick Start with {contentIds[0] || 'Content ID'}
                </button>
              </div>
            </div>
          ) : (
            liveContent.map(content => (
              <div key={content.id} className="content-card">
                <div className="content-header">
                  <div className="content-info">
                    <h3>{content.title}</h3>
                    <span className="content-id-badge">ID: {content.id}</span>
                  </div>
                  <div className="content-actions">
                    <div className="content-status">
                      <span className={`status-badge ${content.overall_status}`}>
                        {content.overall_status}
                      </span>
                      <span className="progress-text">
                        {Math.round(content.progress)}% healthy
                      </span>
                    </div>
                    <button
                      onClick={() => stopMonitoring(content.id)}
                      className="stop-button"
                      title="Stop monitoring"
                    >
                      <XCircle size={16} />
                    </button>
                  </div>
                </div>

                <div className="segments-flow">
                  <div className="flow-header">
                    <h4>Live Segment Status</h4>
                    <div className="segment-summary">
                      <span className="segment-count">{content.segments.length} segments</span>
                      <span className="failure-count">
                        {content.segments.filter(s => s.status === 'failure').length} failures
                      </span>
                    </div>
                  </div>

                  <div className="segments-container">
                    {content.segments.map((segment, index) => (
                      <div
                        key={segment.id}
                        className={`segment-block ${segment.status}`}
                        style={{
                          backgroundColor: getStatusColor(segment.status),
                          animationDelay: `${index * 0.05}s`
                        }}
                        title={`Segment ${segment.id} - ${segment.status}${segment.error_message ? ': ' + segment.error_message : ''}`}
                      >
                        <div className="segment-content">
                          {getSegmentStatusIcon(segment.status)}
                          <span className="segment-id">{segment.id}</span>
                          {segment.retry_count > 0 && (
                            <span className="retry-count">{segment.retry_count}</span>
                          )}
                        </div>
                        {segment.status === 'failure' && (
                          <div className="failure-indicator">!</div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="content-stats">
                  <div className="stat success">
                    <span className="stat-value">{content.segments.filter(s => s.status === 'success').length}</span>
                    <span className="stat-label">Successful</span>
                  </div>
                  <div className="stat failure">
                    <span className="stat-value">{content.segments.filter(s => s.status === 'failure').length}</span>
                    <span className="stat-label">Failed</span>
                  </div>
                  <div className="stat checking">
                    <span className="stat-value">{content.segments.filter(s => s.status === 'checking').length}</span>
                    <span className="stat-label">Checking</span>
                  </div>
                  <div className="stat pending">
                    <span className="stat-value">{content.segments.filter(s => s.status === 'pending').length}</span>
                    <span className="stat-label">Pending</span>
                  </div>
                </div>

                <div className="content-activity">
                  <div className="activity-header">
                    <h4>Activity Monitor</h4>
                    <button
                      onClick={() => setContentLogs(prev => ({ ...prev, [content.id]: [] }))}
                      className="clear-logs-button"
                      title="Clear activity logs"
                    >
                      Clear
                    </button>
                  </div>
                  <div className="activity-container">
                    {(!contentLogs[content.id] || contentLogs[content.id].length === 0) ? (
                      <div className="no-logs">
                        <Activity size={20} />
                        <span>No activity yet</span>
                      </div>
                    ) : (
                      contentLogs[content.id].map((log, index) => (
                        <div key={index} className={`log-entry ${log.type}`}>
                          <span className="log-timestamp">{log.timestamp}</span>
                          <span className="log-message">{log.message}</span>
                        </div>
                      ))
                    )}
                  </div>
                </div>

                {content.last_updated && (
                  <div className="last-updated">
                    <Clock size={12} />
                    Last updated: {new Date(content.last_updated).toLocaleTimeString()}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

export default LiveContentApp;
