import React, { useState, useEffect } from 'react';
import {
  CheckCircle,
  XCircle,
  AlertTriangle,
  Clock,
  Activity,
  Shield,
  Zap,
  TrendingUp,
  AlertCircle,
  RefreshCw
} from 'lucide-react';
import './ValidationDashboard.css';

const ValidationDashboard = ({ config }) => {
  const [validationResults, setValidationResults] = useState([]);
  const [alertHistory, setAlertHistory] = useState([]);
  const [alertStats, setAlertStats] = useState({});
  const [isLoading, setIsLoading] = useState(false);
  const [selectedContent, setSelectedContent] = useState('');

  useEffect(() => {
    fetchAlertHistory();
    fetchAlertStats();
  }, []);

  const fetchAlertHistory = async () => {
    try {
      const response = await fetch(`${config.apiBaseUrl}/api/alerts/history?limit=20`);
      const data = await response.json();
      if (data.success) {
        setAlertHistory(data.alerts);
      }
    } catch (error) {
      console.error('Error fetching alert history:', error);
    }
  };

  const fetchAlertStats = async () => {
    try {
      const response = await fetch(`${config.apiBaseUrl}/api/alerts/stats`);
      const data = await response.json();
      if (data.success) {
        setAlertStats(data.stats);
      }
    } catch (error) {
      console.error('Error fetching alert stats:', error);
    }
  };

  const runValidation = async (contentId) => {
    if (!contentId) {
      alert('Please enter a content ID');
      return;
    }

    setIsLoading(true);
    try {
      const response = await fetch(`${config.apiBaseUrl}/api/validation/validate-content?content_id=${contentId}`, {
        method: 'POST'
      });
      const data = await response.json();

      if (data.success) {
        setValidationResults(prev => [data.validation_results, ...prev.slice(0, 4)]);
      } else {
        alert(`Validation failed: ${data.error}`);
      }
    } catch (error) {
      console.error('Error running validation:', error);
      alert('Error running validation');
    } finally {
      setIsLoading(false);
    }
  };

  const testAlertSystem = async () => {
    try {
      const response = await fetch(`${config.apiBaseUrl}/api/alerts/test`, {
        method: 'POST'
      });
      const data = await response.json();

      if (data.success) {
        alert('Test alert sent successfully!');
        fetchAlertHistory();
        fetchAlertStats();
      } else {
        alert(`Alert test failed: ${data.error}`);
      }
    } catch (error) {
      console.error('Error testing alerts:', error);
      alert('Error testing alert system');
    }
  };

  const getStatusIcon = (status) => {
    switch (status) {
      case 'pass':
        return <CheckCircle className="status-icon success" size={16} />;
      case 'warning':
        return <AlertTriangle className="status-icon warning" size={16} />;
      case 'fail':
        return <XCircle className="status-icon error" size={16} />;
      default:
        return <Clock className="status-icon pending" size={16} />;
    }
  };

  const getSeverityIcon = (severity) => {
    switch (severity) {
      case 'low':
        return <Activity className="severity-icon low" size={16} />;
      case 'medium':
        return <AlertTriangle className="severity-icon medium" size={16} />;
      case 'high':
        return <AlertCircle className="severity-icon high" size={16} />;
      case 'critical':
        return <Zap className="severity-icon critical" size={16} />;
      default:
        return <Activity className="severity-icon" size={16} />;
    }
  };

  const formatTimestamp = (timestamp) => {
    return new Date(timestamp).toLocaleString();
  };

  return (
    <div className="validation-dashboard">
      <div className="dashboard-header">
        <h1>Validation & Alerts Dashboard</h1>
        <p>Monitor content validation results and system alerts</p>
      </div>

      {/* Controls */}
      <div className="dashboard-controls">
        <div className="validation-controls">
          <input
            type="text"
            value={selectedContent}
            onChange={(e) => setSelectedContent(e.target.value)}
            placeholder="Enter Content ID for validation"
            className="content-input"
          />
          <button
            onClick={() => runValidation(selectedContent)}
            disabled={isLoading}
            className="validate-btn primary"
          >
            {isLoading ? (
              <>
                <RefreshCw size={16} className="spinning" />
                Validating...
              </>
            ) : (
              <>
                <Shield size={16} />
                Run Validation
              </>
            )}
          </button>
          <button
            onClick={testAlertSystem}
            className="test-btn secondary"
          >
            <Zap size={16} />
            Test Alerts
          </button>
        </div>
      </div>

      <div className="dashboard-grid">
        {/* Alert Statistics */}
        <div className="dashboard-card">
          <h3>Alert Statistics</h3>
          <div className="stats-grid">
            <div className="stat-item">
              <span className="stat-label">Total Alerts</span>
              <span className="stat-value">{alertStats.total || 0}</span>
            </div>
            <div className="stat-item">
              <span className="stat-label">Last 24h</span>
              <span className="stat-value">{alertStats.last_24h || 0}</span>
            </div>
            {alertStats.by_severity && Object.entries(alertStats.by_severity).map(([severity, count]) => (
              <div key={severity} className="stat-item">
                <span className="stat-label">{severity.charAt(0).toUpperCase() + severity.slice(1)}</span>
                <span className={`stat-value ${severity}`}>{count}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Recent Validation Results */}
        <div className="dashboard-card validation-results">
          <h3>Recent Validation Results</h3>
          {validationResults.length === 0 ? (
            <div className="empty-state">
              <Shield size={48} />
              <p>No validation results yet</p>
              <p className="sub-text">Run validation on content to see results here</p>
            </div>
          ) : (
            <div className="results-list">
              {validationResults.map((result, index) => (
                <div key={index} className="validation-result">
                  <div className="result-header">
                    <h4>Content: {result.content_id}</h4>
                    <span className={`overall-status ${result.overall_status}`}>
                      {result.overall_status}
                    </span>
                  </div>
                  <div className="result-summary">
                    <div className="summary-stats">
                      <span className="stat">
                        <CheckCircle size={14} className="success" />
                        {result.summary?.passed || 0} passed
                      </span>
                      <span className="stat">
                        <AlertTriangle size={14} className="warning" />
                        {result.summary?.warnings || 0} warnings
                      </span>
                      <span className="stat">
                        <XCircle size={14} className="error" />
                        {result.summary?.failed || 0} failed
                      </span>
                    </div>
                    <span className="timestamp">{formatTimestamp(result.timestamp)}</span>
                  </div>

                  {result.results && result.results.length > 0 && (
                    <div className="validation-checks">
                      {result.results.slice(0, 5).map((check, checkIndex) => (
                        <div key={checkIndex} className="validation-check">
                          {getStatusIcon(check.status)}
                          <span className="check-message">{check.message}</span>
                          <span className="check-type">{check.check_type}</span>
                        </div>
                      ))}
                      {result.results.length > 5 && (
                        <div className="more-checks">
                          +{result.results.length - 5} more checks
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Alert History */}
        <div className="dashboard-card alert-history">
          <h3>Recent Alerts</h3>
          {alertHistory.length === 0 ? (
            <div className="empty-state">
              <AlertCircle size={48} />
              <p>No alerts yet</p>
              <p className="sub-text">System alerts will appear here</p>
            </div>
          ) : (
            <div className="alerts-list">
              {alertHistory.map((alert, index) => (
                <div key={index} className={`alert-item ${alert.severity}`}>
                  <div className="alert-header">
                    {getSeverityIcon(alert.severity)}
                    <span className="alert-title">{alert.title}</span>
                    <span className="alert-time">{formatTimestamp(alert.timestamp)}</span>
                  </div>
                  <div className="alert-message">{alert.message}</div>
                  {alert.content_id && (
                    <div className="alert-content">Content: {alert.content_id}</div>
                  )}
                  <div className="alert-meta">
                    <span className="alert-type">{alert.alert_type.replace('_', ' ')}</span>
                    <span className={`alert-severity ${alert.severity}`}>
                      {alert.severity.toUpperCase()}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* System Health */}
        <div className="dashboard-card system-health">
          <h3>System Health</h3>
          <div className="health-metrics">
          </div>
        </div>
      </div>
    </div>
  );
};

export default ValidationDashboard;
