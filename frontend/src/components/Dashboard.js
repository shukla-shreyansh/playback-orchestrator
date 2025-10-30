import React, { useState, useEffect, useCallback } from 'react';
import {
  BarChart3,
  Settings,
  HelpCircle,
  Monitor,
  Play,
  Plus,
  Activity,
  CheckCircle,
  XCircle,
  Clock,
  RefreshCw,
  Tv,
  FileText,
  Database,
  Shield,
  Square,
  StopCircle
} from 'lucide-react';
import { getConfig } from '../config/environments';
import ValidationDashboard from './ValidationDashboard';
import './Dashboard.css';

const Dashboard = () => {
  const [activeTab, setActiveTab] = useState('dashboard');
  const [liveContent, setLiveContent] = useState([]);
  const [isConnected, setIsConnected] = useState(false);
  const [socket, setSocket] = useState(null);
  const [config] = useState(getConfig());
  const [contentIdInput, setContentIdInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [stats, setStats] = useState({
    totalContent: 0,
    activeMonitoring: 0,
    successRate: 0,
    failedSegments: 0
  });

  // WebSocket connection
  useEffect(() => {
    const connectWebSocket = () => {
      const ws = new WebSocket(`${config.wsBaseUrl}/ws`);

      ws.onopen = () => {
        console.log("WebSocket connected");
        setIsConnected(true);
        ws.send(JSON.stringify({ action: "refresh" }));
      };

      ws.onmessage = (event) => {
        const message = JSON.parse(event.data);
        if (message.type === "content_update") {
          setLiveContent(prev => {
            const existing = prev.find(c => c.id === message.content.id);
            if (existing) {
              return prev.map(c => c.id === message.content.id ? message.content : c);
            } else {
              return [...prev, message.content];
            }
          });
        }
      };

      ws.onerror = () => {
        setIsConnected(false);
      };

      ws.onclose = () => {
        setIsConnected(false);
        setTimeout(connectWebSocket, 3000);
      };

      setSocket(ws);
    };

    connectWebSocket();
    return () => socket?.close();
  }, [config.wsBaseUrl]);

  // Calculate stats
  useEffect(() => {
    const totalContent = liveContent.length;
    const activeMonitoring = liveContent.filter(c => c.overall_status === 'live').length;
    const allSegments = liveContent.flatMap(c => c.segments);
    const successfulSegments = allSegments.filter(s => s.status === 'success').length;
    const failedSegments = allSegments.filter(s => s.status === 'failure').length;
    const successRate = allSegments.length > 0 ? (successfulSegments / allSegments.length) * 100 : 0;

    setStats({
      totalContent,
      activeMonitoring,
      successRate: Math.round(successRate),
      failedSegments
    });
  }, [liveContent]);

  const handleAddContent = async (contentId) => {
    if (!contentId || !contentId.trim()) {
      alert('Please enter a valid content ID');
      return;
    }

    setIsLoading(true);
    try {
      const response = await fetch(`${config.apiBaseUrl}/api/live-content/add?content_id=${contentId}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        }
      });

      if (response.ok) {
        const result = await response.json();
        console.log('Content added successfully:', result);

        // Clear the input field
        setContentIdInput('');

        // Optionally show success message
        alert(`Content ${contentId} added successfully!`);

        // Refresh the content list via WebSocket
        if (socket && socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ action: "refresh" }));
        }
      } else {
        const errorData = await response.json();
        console.error('Failed to add content:', errorData);
        alert(`Failed to add content: ${errorData.detail || 'Unknown error'}`);
      }
    } catch (error) {
      console.error('Error adding content:', error);
      alert(`Error adding content: ${error.message}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleStopContent = async (contentId) => {
    if (!window.confirm(`Are you sure you want to stop monitoring content ${contentId}?`)) {
      return;
    }

    try {
      const response = await fetch(`${config.apiBaseUrl}/api/live-content/stop/${contentId}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        }
      });

      if (response.ok) {
        const result = await response.json();
        console.log('Content stopped successfully:', result);

        // Remove the content from the local state
        setLiveContent(prev => prev.filter(c => c.id !== contentId));

        // Show success message
        alert(`Monitoring stopped for content ${contentId}`);
      } else {
        const errorData = await response.json();
        console.error('Failed to stop content:', errorData);
        alert(`Failed to stop content: ${errorData.detail || 'Unknown error'}`);
      }
    } catch (error) {
      console.error('Error stopping content:', error);
      alert(`Error stopping content: ${error.message}`);
    }
  };

  const handleStopAllContent = async () => {
    if (liveContent.length === 0) {
      alert('No content is currently being monitored');
      return;
    }

    if (!window.confirm(`Are you sure you want to stop monitoring all ${liveContent.length} content items?`)) {
      return;
    }

    try {
      const stopPromises = liveContent.map(content =>
        fetch(`${config.apiBaseUrl}/api/live-content/stop/${content.id}`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          }
        })
      );

      await Promise.all(stopPromises);

      // Clear all content from local state
      setLiveContent([]);

      alert('All content monitoring stopped successfully');
    } catch (error) {
      console.error('Error stopping all content:', error);
      alert(`Error stopping all content: ${error.message}`);
    }
  };

  const renderDashboard = () => (
    <div className="dashboard-content">
      <div className="dashboard-header">
        <h1>Dashboard</h1>
        <p>Overview of your live content monitoring activities and statistics</p>
      </div>

      <div className="dashboard-grid">
        {/* Recent Activity Card */}
        <div className="dashboard-card">
          <h3>Recent Activity</h3>
          <div className="activity-content">
            {liveContent.length === 0 ? (
              <div className="welcome-message">
                <p>Welcome to your Live Content Orchestrator Dashboard!</p>
                <p>This is where you'll see an overview of your live content monitoring activities, statistics, and recent insights.</p>
                <p className="start-message">Start monitoring live content to see your activity here.</p>
              </div>
            ) : (
              <div className="activity-list">
                {liveContent.slice(0, 5).map(content => (
                  <div key={content.id} className="activity-item">
                    <div className="activity-icon">
                      {content.overall_status === 'live' ?
                        <Activity className="status-live" /> :
                        <Clock className="status-pending" />
                      }
                    </div>
                    <div className="activity-details">
                      <span className="activity-title">{content.title}</span>
                      <span className="activity-time">
                        {content.last_updated ? new Date(content.last_updated).toLocaleTimeString() : 'Just now'}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Statistics Card */}
        <div className="dashboard-card">
          <h3>Statistics</h3>
          <div className="stats-content">
            <div className="stat-item">
              <span className="stat-label">Content Monitored</span>
              <span className="stat-value primary">{stats.totalContent}</span>
            </div>
            <div className="stat-item">
              <span className="stat-label">Active Monitoring</span>
              <span className="stat-value primary">{stats.activeMonitoring}</span>
            </div>
            <div className="stat-item">
              <span className="stat-label">Success Rate</span>
              <span className="stat-value primary">{stats.successRate > 0 ? `${stats.successRate}%` : 'N/A'}</span>
            </div>
            <div className="stat-item">
              <span className="stat-label">Failed Segments</span>
              <span className="stat-value danger">{stats.failedSegments}</span>
            </div>
          </div>
        </div>

        {/* Quick Actions Card */}
        <div className="dashboard-card">
          <h3>Quick Actions</h3>
          <div className="actions-content">
            <button
              className="action-button primary"
              onClick={() => setActiveTab('monitor')}
            >
              <Plus size={16} />
              Start Monitoring
            </button>
            <button
              className="action-button secondary"
              onClick={() => setActiveTab('monitor')}
            >
              <FileText size={16} />
              View Live Content
            </button>
            <button
              className="action-button secondary"
              onClick={() => setActiveTab('settings')}
            >
              <Settings size={16} />
              Settings
            </button>
          </div>
        </div>
      </div>

      {/* Environment Info */}
      <div className="environment-info">
        <div className="env-badge">
          <span className="env-label">Environment:</span>
          <span className={`env-value ${config.environment}`}>{config.name}</span>
        </div>
        <div className="connection-status">
          <div className={`status-dot ${isConnected ? 'connected' : 'disconnected'}`}></div>
          <span>{isConnected ? 'Connected' : 'Disconnected'}</span>
        </div>
      </div>
    </div>
  );

  const renderMonitor = () => {
    const handleAddContentClick = async () => {
      const contentId = contentIdInput.trim() || 'live-content-1';
      await handleAddContent(contentId);
    };

    return (
      <div className="monitor-content">
        <div className="monitor-header">
          <h1>Live Content Monitor</h1>
          <p>Monitor and manage your live content streams</p>
        </div>

        <div className="monitor-controls">
          <div className="content-input">
            <input
              type="text"
              value={contentIdInput}
              onChange={(e) => setContentIdInput(e.target.value)}
              placeholder="Enter Content ID (e.g., live-content-1)"
              className="content-id-input"
              onKeyPress={(e) => e.key === 'Enter' && handleAddContentClick()}
            />
            <button
              className="add-content-btn"
              onClick={handleAddContentClick}
              disabled={isLoading}
            >
              {isLoading ? (
                <>
                  <RefreshCw size={16} className="spinning" />
                  Adding...
                </>
              ) : (
                <>
                  <Plus size={16} />
                  Add Content
                </>
              )}
            </button>
            {liveContent.length > 0 && (
              <button
                className="stop-all-btn"
                onClick={handleStopAllContent}
                title="Stop monitoring all content"
              >
                <StopCircle size={16} />
                Stop All ({liveContent.length})
              </button>
            )}
          </div>
        </div>

        <div className="content-grid">
        {liveContent.map(content => (
          <div key={content.id} className="content-card">
            <div className="content-header">
              <div className="content-title-section">
                <h3>{content.title}</h3>
                <span className="content-id">ID: {content.id}</span>
              </div>
              <button
                className="stop-content-btn"
                onClick={() => handleStopContent(content.id)}
                title={`Stop monitoring ${content.id}`}
              >
                <Square size={14} />
              </button>
            </div>

            <div className="content-status">
              <div className={`status-badge ${content.overall_status}`}>
                {content.overall_status}
              </div>
              <div className="progress-info">
                {Math.round(content.progress)}% healthy
              </div>
            </div>

            <div className="segments-preview">
              <div className="segments-header">
                <span>Segments: {content.segments.length}</span>
                <span className="failures">
                  Failures: {content.segments.filter(s => s.status === 'failure').length}
                </span>
              </div>
              <div className="segments-bar">
                {content.segments.slice(0, 10).map((segment, idx) => (
                  <div
                    key={segment.id}
                    className={`segment-indicator ${segment.status}`}
                    title={`${segment.id}: ${segment.status}`}
                  />
                ))}
                {content.segments.length > 10 && (
                  <span className="more-segments">+{content.segments.length - 10}</span>
                )}
              </div>
            </div>

            <div className="content-actions">
              <button
                className="action-btn stop-btn"
                onClick={() => handleStopContent(content.id)}
              >
                <StopCircle size={16} />
                Stop Monitoring
              </button>
            </div>
          </div>
        ))}

        {liveContent.length === 0 && (
          <div className="empty-state">
            <Tv size={48} />
            <h3>No Content Being Monitored</h3>
            <p>Add content IDs to start monitoring live streams</p>
          </div>
        )}
      </div>
    </div>
    );
  };

  const renderSettings = () => (
    <div className="settings-content">
      <div className="settings-header">
        <h1>Settings</h1>
        <p>Configure your monitoring environment and preferences</p>
      </div>

      <div className="settings-grid">
        <div className="settings-card">
          <h3>Environment Configuration</h3>
          <div className="setting-item">
            <label>Current Environment</label>
            <div className="env-display">
              <span className={`env-badge ${config.environment}`}>{config.name}</span>
            </div>
          </div>
          <div className="setting-item">
            <label>API Base URL</label>
            <input type="text" value={config.apiBaseUrl} readOnly />
          </div>
          <div className="setting-item">
            <label>WebSocket URL</label>
            <input type="text" value={config.wsBaseUrl} readOnly />
          </div>
        </div>

        <div className="settings-card">
          <h3>Default Content IDs</h3>
          <div className="content-ids-list">
            {config.defaultContentIds.map((id, index) => (
              <div key={index} className="content-id-item">
                <span>{id}</span>
                <button
                  className="use-btn"
                  onClick={() => handleAddContent(id)}
                >
                  Use
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="settings-card">
          <h3>Features</h3>
          <div className="features-list">
            <div className="feature-item">
              <span>Mock Data</span>
              <span className={`feature-status ${config.features.mockData ? 'enabled' : 'disabled'}`}>
                {config.features.mockData ? 'Enabled' : 'Disabled'}
              </span>
            </div>
            <div className="feature-item">
              <span>Debug Mode</span>
              <span className={`feature-status ${config.features.debugMode ? 'enabled' : 'disabled'}`}>
                {config.features.debugMode ? 'Enabled' : 'Disabled'}
              </span>
            </div>
            <div className="feature-item">
              <span>Slack Alerts</span>
              <span className={`feature-status ${config.features.slackAlerts ? 'enabled' : 'disabled'}`}>
                {config.features.slackAlerts ? 'Enabled' : 'Disabled'}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="app-container">
      {/* Sidebar */}
      <div className="sidebar">
        <div className="sidebar-header">
          <div className="logo">
            <Tv className="logo-icon" />
            <span className="logo-text">Playback Orchestrator</span>
          </div>
        </div>

        <nav className="sidebar-nav">
          <button
            className={`nav-item ${activeTab === 'dashboard' ? 'active' : ''}`}
            onClick={() => setActiveTab('dashboard')}
          >
            <BarChart3 size={20} />
            <span>Dashboard</span>
          </button>

          <button
            className={`nav-item ${activeTab === 'monitor' ? 'active' : ''}`}
            onClick={() => setActiveTab('monitor')}
          >
            <Monitor size={20} />
            <span>Live Monitor</span>
          </button>

          <button
            className={`nav-item ${activeTab === 'validation' ? 'active' : ''}`}
            onClick={() => setActiveTab('validation')}
          >
            <Shield size={20} />
            <span>Validation</span>
          </button>

          <button
            className={`nav-item ${activeTab === 'settings' ? 'active' : ''}`}
            onClick={() => setActiveTab('settings')}
          >
            <Settings size={20} />
            <span>Settings</span>
          </button>
        </nav>

        <div className="sidebar-footer">
          <div className="dark-mode-toggle">
            <span>Dark Mode</span>
            <div className="toggle-switch">
              <input type="checkbox" id="darkMode" />
              <label htmlFor="darkMode"></label>
            </div>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="main-content">
        {activeTab === 'dashboard' && renderDashboard()}
        {activeTab === 'monitor' && renderMonitor()}
        {activeTab === 'validation' && <ValidationDashboard config={config} />}
        {activeTab === 'settings' && renderSettings()}
      </div>
    </div>
  );
};

export default Dashboard;
