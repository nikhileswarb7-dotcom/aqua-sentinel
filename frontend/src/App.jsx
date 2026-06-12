/* App.jsx */
import React, { useState, useEffect, useRef } from 'react';
import { 
  Activity, 
  Settings, 
  AlertTriangle, 
  Video, 
  Play, 
  Pause, 
  Square, 
  RefreshCw, 
  Volume2, 
  Bell, 
  Plus, 
  Trash2, 
  CheckCircle,
  Camera,
  ExternalLink,
  Shield,
  ShieldAlert,
  List
} from 'lucide-react';

function App() {
  const [activeTab, setActiveTab] = useState('monitor');
  const [status, setStatus] = useState({
    status: 'stopped',
    fps: 0,
    total_alerts: 0,
    active_tracks: [],
    current_source: '0',
    progress: 0.0,
    frame_count: 0
  });

  const [config, setConfig] = useState({
    email_alerts: false,
    audio_alerts: true,
    video_source: '0'
  });

  const [videos, setVideos] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [activeAlert, setActiveAlert] = useState(null);
  
  // ROI variables
  const [roiPoints, setRoiPoints] = useState([]);
  const [roiFrameUrl, setRoiFrameUrl] = useState('');
  const [roiStatusMsg, setRoiStatusMsg] = useState('');

  const canvasRef = useRef(null);
  const imageRef = useRef(null);
  const wsRef = useRef(null);

  // Connect WebSocket for real-time status updates
  useEffect(() => {
    const hostname = window.location.hostname || 'localhost';
    const wsUrl = `ws://${hostname}:8000/api/ws`;
    console.log(`Connecting to WebSocket: ${wsUrl}`);
    
    const connectWs = () => {
      const socket = new WebSocket(wsUrl);
      wsRef.current = socket;

      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          setStatus(data);
        } catch (err) {
          console.error("Error parsing WebSocket data:", err);
        }
      };

      socket.onclose = () => {
        console.log("WebSocket disconnected. Retrying in 3 seconds...");
        setTimeout(() => {
          if (activeTab === 'monitor') connectWs();
        }, 3000);
      };

      socket.onerror = (err) => {
        console.error("WebSocket error:", err);
      };
    };

    connectWs();

    return () => {
      if (wsRef.current) wsRef.current.close();
    };
  }, [activeTab]);

  // Fetch initial config and video files
  useEffect(() => {
    fetch('/api/config')
      .then(res => res.json())
      .then(data => setConfig(data))
      .catch(err => console.error("Error fetching config:", err));

    fetch('/api/videos')
      .then(res => res.json())
      .then(data => setVideos(data.videos))
      .catch(err => console.error("Error fetching videos list:", err));
      
    fetch('/api/roi')
      .then(res => res.json())
      .then(data => {
        if (data.pool_polygon) setRoiPoints(data.pool_polygon);
      })
      .catch(err => console.error("Error fetching ROI:", err));
  }, []);

  // Fetch alerts whenever changing to history tab
  useEffect(() => {
    if (activeTab === 'history') {
      fetchAlerts();
    }
  }, [activeTab]);

  // Fetch ROI frame when going to setup tab
  useEffect(() => {
    if (activeTab === 'roi') {
      loadRoiFrame();
    }
  }, [activeTab]);

  const fetchAlerts = () => {
    fetch('/api/alerts')
      .then(res => res.json())
      .then(data => setAlerts(data))
      .catch(err => console.error("Error fetching alerts:", err));
  };

  const loadRoiFrame = () => {
    // Generate a fresh unique URL to bypass cache
    setRoiFrameUrl(`/api/roi_frame?t=${Date.now()}`);
  };

  // Run control commands (Start / Stop / Pause / Resume)
  const sendControl = (action) => {
    fetch('/api/control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action })
    })
      .then(res => res.json())
      .then(data => {
        setStatus(prev => ({ ...prev, status: data.status }));
      })
      .catch(err => console.error(`Error sending control ${action}:`, err));
  };

  // Save Config parameters
  const saveConfig = (updatedConfig) => {
    const newConfig = { ...config, ...updatedConfig };
    setConfig(newConfig);
    fetch('/api/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(newConfig)
    })
      .then(res => res.json())
      .then(data => {
        // Automatically restart feed or load new source if changed
        loadRoiFrame();
      })
      .catch(err => console.error("Error updating config:", err));
  };

  // Canvas interaction to draw ROI
  const handleImageLoad = (e) => {
    const img = e.target;
    const canvas = canvasRef.current;
    if (canvas) {
      canvas.width = img.naturalWidth;
      canvas.height = img.naturalHeight;
      drawRoiOnCanvas();
    }
  };

  const handleCanvasClick = (e) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    
    // Scale client coordinate clicks to actual image resolution coordinate mapping
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    
    const x = Math.round((e.clientX - rect.left) * scaleX);
    const y = Math.round((e.clientY - rect.top) * scaleY);
    
    const newPoints = [...roiPoints, [x, y]];
    setRoiPoints(newPoints);
  };

  const drawRoiOnCanvas = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    
    ctx.fillStyle = '#06b6d4'; // brand color cyan
    ctx.strokeStyle = '#06b6d4';
    ctx.lineWidth = 3;
    
    roiPoints.forEach((pt, index) => {
      // Draw anchor point
      ctx.beginPath();
      ctx.arc(pt[0], pt[1], 6, 0, 2 * Math.PI);
      ctx.fill();
      
      // Add text offset labels
      ctx.fillStyle = '#ffffff';
      ctx.font = 'bold 14px sans-serif';
      ctx.fillText(index.toString(), pt[0] + 10, pt[1] - 5);
      ctx.fillStyle = '#06b6d4';
      
      // Connect line segments
      if (index > 0) {
        ctx.beginPath();
        ctx.moveTo(roiPoints[index - 1][0], roiPoints[index - 1][1]);
        ctx.lineTo(pt[0], pt[1]);
        ctx.stroke();
      }
    });
    
    // Connect back to starting point for closed polygon
    if (roiPoints.length >= 3) {
      ctx.beginPath();
      ctx.moveTo(roiPoints[roiPoints.length - 1][0], roiPoints[roiPoints.length - 1][1]);
      ctx.lineTo(roiPoints[0][0], roiPoints[0][1]);
      ctx.stroke();
      
      // Fill semi-transparent inside
      ctx.fillStyle = 'rgba(6, 182, 212, 0.1)';
      ctx.beginPath();
      ctx.moveTo(roiPoints[0][0], roiPoints[0][1]);
      roiPoints.slice(1).forEach(pt => ctx.lineTo(pt[0], pt[1]));
      ctx.closePath();
      ctx.fill();
    }
  };

  // Re-draw canvas whenever coordinates update
  useEffect(() => {
    drawRoiOnCanvas();
  }, [roiPoints]);

  const clearRoiPoints = () => {
    setRoiPoints([]);
    setRoiStatusMsg("Cleared. Draw at least 3 points to save.");
  };

  const saveRoiPoints = () => {
    if (roiPoints.length < 3) {
      setRoiStatusMsg("Error: Minimum of 3 points required.");
      return;
    }
    setRoiStatusMsg("Saving ROI coordinates...");
    fetch('/api/roi', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pool_polygon: roiPoints })
    })
      .then(res => res.json())
      .then(data => {
        setRoiStatusMsg("✅ ROI polygon successfully updated!");
        setTimeout(() => setRoiStatusMsg(""), 3000);
      })
      .catch(err => {
        console.error("Error saving ROI:", err);
        setRoiStatusMsg("❌ Failed to save coordinates");
      });
  };

  return (
    <div className="app-container">
      {/* Header Bar */}
      <header className="header">
        <div className="brand-section">
          <Shield className="brand-icon" size={28} />
          <h1 className="brand-name">AquaSentinel</h1>
        </div>
        
        {/* Nav tabs */}
        <nav className="nav-tabs">
          <button 
            className={`nav-tab ${activeTab === 'monitor' ? 'active' : ''}`}
            onClick={() => setActiveTab('monitor')}
          >
            <Activity size={16} /> Live Monitor
          </button>
          <button 
            className={`nav-tab ${activeTab === 'roi' ? 'active' : ''}`}
            onClick={() => setActiveTab('roi')}
          >
            <Camera size={16} /> Pool ROI Setup
          </button>
          <button 
            className={`nav-tab ${activeTab === 'history' ? 'active' : ''}`}
            onClick={() => setActiveTab('history')}
          >
            <List size={16} /> Threat Logs
          </button>
          <button 
            className={`nav-tab ${activeTab === 'settings' ? 'active' : ''}`}
            onClick={() => setActiveTab('settings')}
          >
            <Settings size={16} /> Settings
          </button>
        </nav>
      </header>

      {/* Main View Area */}
      <main className="main-content">
        
        {/* 1. MONITOR VIEW */}
        {activeTab === 'monitor' && (
          <div className="dashboard-grid">
            
            {/* Left Column: Live Video stream */}
            <div className="glass-card monitor-feed-card">
              <div className="panel-header">
                <h2>Video Stream Feed</h2>
                <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                  <span className="stat-label">Source:</span>
                  <code style={{ fontSize: '0.8rem', background: 'rgba(255,255,255,0.05)', padding: '2px 6px', borderRadius: '4px' }}>
                    {status.current_source === '0' ? 'Webcam (0)' : status.current_source}
                  </code>
                </div>
              </div>

              <div className="video-container">
                {status.status !== 'stopped' ? (
                  <img 
                    src="/api/video_feed" 
                    alt="Processed Stream" 
                    className="video-feed"
                    onError={(e) => {
                      e.target.style.display = 'none';
                    }}
                  />
                ) : (
                  <div className="video-placeholder">
                    <Video size={48} className="brand-icon" style={{ opacity: 0.4 }} />
                    <p>Monitoring is currently offline</p>
                    <button className="btn btn-primary" onClick={() => sendControl('start')}>
                      <Play size={16} /> Start System
                    </button>
                  </div>
                )}
                
                {/* Status indicator overlay badge */}
                {status.status !== 'stopped' && (
                  <div className={`status-overlay-badge status-${status.status}`}>
                    <span className={`indicator-dot ${status.status === 'running' ? 'active' : ''}`} />
                    {status.status}
                  </div>
                )}
              </div>

              {/* Media Player controller row */}
              <div className="controls-row">
                {status.status === 'stopped' ? (
                  <button className="btn btn-primary" onClick={() => sendControl('start')}>
                    <Play size={16} /> Start Monitoring
                  </button>
                ) : (
                  <>
                    {status.status === 'running' ? (
                      <button className="btn btn-secondary" onClick={() => sendControl('pause')}>
                        <Pause size={16} /> Pause
                      </button>
                    ) : (
                      <button className="btn btn-primary" onClick={() => sendControl('resume')}>
                        <Play size={16} /> Resume
                      </button>
                    )}
                    <button className="btn btn-danger" onClick={() => sendControl('stop')}>
                      <Square size={16} /> Stop Feed
                    </button>
                  </>
                )}
              </div>
            </div>

            {/* Right Column: Telemetry list and alert counters */}
            <div className="glass-card telemetry-panel">
              <div className="panel-header">
                <h2>System Analytics</h2>
                <span className="threat-badge badge-safe">ONLINE</span>
              </div>

              {/* Counters */}
              <div className="stats-summary">
                <div className="stat-box">
                  <span className="stat-label">Active Swimmers</span>
                  <span className="stat-value">{status.active_tracks.length}</span>
                </div>
                <div className="stat-box">
                  <span className="stat-label">Alerts Triggered</span>
                  <span className={`stat-value ${status.total_alerts > 0 ? 'danger' : ''}`}>
                    {status.total_alerts}
                  </span>
                </div>
              </div>

              <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                <h3 style={{ fontSize: '1.05rem', color: '#fff' }}>Tracked Entities</h3>
                
                <div className="trackers-list">
                  {status.active_tracks.length > 0 ? (
                    status.active_tracks.map((track) => (
                      <div 
                        key={track.id} 
                        className={`tracker-card ${
                          track.status === 'CRITICAL' ? 'danger-alert' : 
                          track.status === 'WARNING' ? 'warning-alert' : ''
                        }`}
                      >
                        <div className="tracker-top">
                          <span className="tracker-id">{track.id}</span>
                          <span className={`threat-badge ${
                            track.status === 'CRITICAL' ? 'badge-critical' : 
                            track.status === 'WARNING' ? 'badge-warning' : 'badge-safe'
                          }`}>
                            {track.status}
                          </span>
                        </div>

                        <div className="risk-section">
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', marginBottom: '0.2rem' }}>
                            <span>Drowning Risk Score:</span>
                            <span style={{ fontWeight: '700' }}>{Math.round(track.risk_score * 100)}%</span>
                          </div>
                          <div className="risk-bar-bg">
                            <div 
                              className="risk-bar-fill" 
                              style={{ 
                                width: `${track.risk_score * 100}%`,
                                backgroundColor: 
                                  track.status === 'CRITICAL' ? 'var(--color-critical)' : 
                                  track.status === 'WARNING' ? 'var(--color-warning)' : 'var(--color-safe)'
                              }}
                            />
                          </div>
                        </div>

                        <div className="tracker-footer-meta">
                          <span>Pool status: {track.in_pool ? 'In Water' : 'Outside'}</span>
                          {track.last_seen_frames_ago > 0 && (
                            <span style={{ color: 'var(--color-warning)' }}>
                              Missing {Math.round(track.last_seen_frames_ago / 30)}s
                            </span>
                          )}
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="no-trackers">
                      No individuals detected in the ROI tracking field
                    </div>
                  )}
                </div>
              </div>

              {/* Running summary telemetry */}
              <div style={{ fontSize: '0.8rem', color: 'var(--color-text-muted)', borderTop: '1px solid var(--border-color)', paddingTop: '1rem', display: 'flex', justifyContent: 'space-between' }}>
                <span>Processing Frame: {status.frame_count}</span>
                <span>Configured FPS: {status.fps.toFixed(1)}</span>
              </div>
            </div>
          </div>
        )}

        {/* 2. ROI CANVAS SETUP VIEW */}
        {activeTab === 'roi' && (
          <div className="roi-setup-container">
            {/* Left side: Canvas Editor */}
            <div className="glass-card roi-canvas-card">
              <div className="panel-header">
                <h2>Pool Region Boundary Setup</h2>
                {roiStatusMsg && <span style={{ fontSize: '0.85rem', color: 'var(--color-brand)' }}>{roiStatusMsg}</span>}
              </div>

              <div className="canvas-wrapper">
                {roiFrameUrl ? (
                  <>
                    <img 
                      ref={imageRef}
                      src={roiFrameUrl} 
                      alt="ROI Reference" 
                      className="roi-bg-img"
                      onLoad={handleImageLoad}
                    />
                    <canvas 
                      ref={canvasRef}
                      className="roi-canvas"
                      onClick={handleCanvasClick}
                    />
                  </>
                ) : (
                  <div style={{ color: 'var(--color-text-muted)', padding: '2rem', textAlign: 'center' }}>
                    <Camera size={48} style={{ opacity: 0.4 }} />
                    <p>Loading reference video frame...</p>
                  </div>
                )}
              </div>

              <div className="controls-row">
                <button className="btn btn-primary" onClick={saveRoiPoints}>
                  <CheckCircle size={16} /> Save ROI Boundaries
                </button>
                <button className="btn btn-secondary" onClick={clearRoiPoints}>
                  <Trash2 size={16} /> Clear Canvas
                </button>
                <button className="btn btn-secondary" onClick={loadRoiFrame}>
                  <RefreshCw size={16} /> Refresh Video Frame
                </button>
              </div>
            </div>

            {/* Right side: instructions / vertices list */}
            <div className="glass-card roi-instructions-card">
              <h2>ROI Instructions</h2>
              
              <div className="instruction-step">
                <div className="step-number">1</div>
                <div className="step-text">Click on the corners of the pool boundaries in clockwise/counter-clockwise direction.</div>
              </div>
              <div className="instruction-step">
                <div className="step-number">2</div>
                <div className="step-text">At least 3 coordinates are required to auto-close the polygon area.</div>
              </div>
              <div className="instruction-step">
                <div className="step-number">3</div>
                <div className="step-text">Verify coordinate vertices in the table and save ROI points to system config.</div>
              </div>

              <div style={{ marginTop: '1rem' }}>
                <h3 style={{ fontSize: '1rem', color: '#fff', marginBottom: '0.5rem' }}>Polygon Vertices ({roiPoints.length})</h3>
                <div className="points-table-container">
                  <table className="points-table">
                    <thead>
                      <tr>
                        <th># ID</th>
                        <th>X Pixel</th>
                        <th>Y Pixel</th>
                      </tr>
                    </thead>
                    <tbody>
                      {roiPoints.map((pt, i) => (
                        <tr key={i}>
                          <td>Point {i}</td>
                          <td>{pt[0]}px</td>
                          <td>{pt[1]}px</td>
                        </tr>
                      ))}
                      {roiPoints.length === 0 && (
                        <tr>
                          <td colSpan="3" style={{ textAlign: 'center', opacity: 0.5 }}>No coordinates drawn yet</td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* 3. ALERTS VIEW */}
        {activeTab === 'history' && (
          <div className="glass-card">
            <div className="panel-header" style={{ marginBottom: '1rem' }}>
              <div>
                <h2>Alert Snapshots Feed</h2>
                <p style={{ fontSize: '0.85rem', color: 'var(--color-text-muted)' }}>Historical logs generated from swimming pool activity checks</p>
              </div>
              <button className="btn btn-secondary" onClick={fetchAlerts}>
                <RefreshCw size={16} /> Refresh Feed
              </button>
            </div>

            {alerts.length > 0 ? (
              <div className="alerts-grid">
                {alerts.map((alert, i) => (
                  <div 
                    key={i} 
                    className={`alert-item-card ${alert.level === 'CRITICAL' ? 'critical-severity' : 'warning-severity'}`}
                    onClick={() => setActiveAlert(alert)}
                  >
                    <div className="alert-img-wrapper">
                      <img 
                        src={`/api/alerts/${alert.filename}`} 
                        alt="Alert Screenshot" 
                        className="alert-thumbnail" 
                        loading="lazy"
                      />
                      <div className="alert-card-overlay">
                        <span className={`threat-badge ${alert.level === 'CRITICAL' ? 'badge-critical' : 'badge-warning'}`}>
                          {alert.level}
                        </span>
                      </div>
                    </div>
                    
                    <div className="alert-card-info">
                      <span className="alert-card-title">{alert.person_id} - Drowning Risk</span>
                      <span className="alert-card-time">{alert.timestamp}</span>
                      <div className="alert-card-risk-row">
                        <span>Risk Score: {alert.risk_score.toFixed(2)}</span>
                        <span style={{ textDecoration: 'underline', color: 'var(--color-brand)' }}>Details</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="no-trackers" style={{ padding: '5rem 1rem' }}>
                <ShieldAlert size={48} className="brand-icon" style={{ opacity: 0.4, marginBottom: '1rem' }} />
                <p>No drowning alert logs detected in the snapshots history database</p>
              </div>
            )}
          </div>
        )}

        {/* 4. SETTINGS VIEW */}
        {activeTab === 'settings' && (
          <div className="settings-grid">
            {/* System config form */}
            <div className="glass-card">
              <h2>Safety Settings Config</h2>
              <div style={{ marginTop: '1.5rem' }}>
                
                {/* Video Source */}
                <div className="form-group">
                  <label className="form-label">Active Monitoring Video Input</label>
                  <select 
                    className="form-select"
                    value={config.video_source}
                    onChange={(e) => saveConfig({ video_source: e.target.value })}
                  >
                    <option value="0">Default Webcam Index (0)</option>
                    {videos.map((vid, idx) => (
                      <option key={idx} value={vid}>{vid} (Local File)</option>
                    ))}
                  </select>
                  <p style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                    Choose between a live connected USB webcam or list of local test video files found in the backend workspace root directory.
                  </p>
                </div>

                <div className="form-group" style={{ marginTop: '1.5rem' }}>
                  <label className="form-label">Real-time Notification Channels</label>
                  
                  {/* Audio Alerts */}
                  <div className="toggle-container">
                    <div className="toggle-text">
                      <span className="toggle-title">System Audio Alert Alarm</span>
                      <span className="toggle-description">Trigger local hardware speakers winsound beeps on warnings and critical activity</span>
                    </div>
                    <label className="switch">
                      <input 
                        type="checkbox" 
                        checked={config.audio_alerts}
                        onChange={(e) => saveConfig({ audio_alerts: e.target.checked })}
                      />
                      <span className="slider" />
                    </label>
                  </div>

                  {/* Email Alerts */}
                  <div className="toggle-container">
                    <div className="toggle-text">
                      <span className="toggle-title">Email Dispatch Trigger</span>
                      <span className="toggle-description">Dispatch warning emails and critical threat notifications to safety supervisors</span>
                    </div>
                    <label className="switch">
                      <input 
                        type="checkbox" 
                        checked={config.email_alerts}
                        onChange={(e) => saveConfig({ email_alerts: e.target.checked })}
                      />
                      <span className="slider" />
                    </label>
                  </div>
                </div>

              </div>
            </div>

            {/* System Details / Compliance Card */}
            <div className="glass-card" style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
              <h2>System Information</h2>
              
              <div style={{ display: 'flex', flexDirection: 'column' }}>
                <div className="sys-info-item">
                  <span style={{ color: 'var(--color-text-muted)' }}>Algorithm Model:</span>
                  <span style={{ fontWeight: '600' }}>YOLOv8 Nano (ONNX/PT)</span>
                </div>
                <div className="sys-info-item">
                  <span style={{ color: 'var(--color-text-muted)' }}>GPU Hardware:</span>
                  <span style={{ fontWeight: '600' }}>Fallback to CPU Optimized</span>
                </div>
                <div className="sys-info-item">
                  <span style={{ color: 'var(--color-text-muted)' }}>Processing Resolution:</span>
                  <span style={{ fontWeight: '600' }}>320x320 Neural Input</span>
                </div>
                <div className="sys-info-item">
                  <span style={{ color: 'var(--color-text-muted)' }}>Privacy Engine status:</span>
                  <span style={{ fontWeight: '600', color: 'var(--color-safe)' }}>GDPR / COPPA Compliant</span>
                </div>
              </div>

              <div style={{ background: 'rgba(6, 182, 212, 0.03)', border: '1px solid rgba(6, 182, 212, 0.2)', padding: '1rem', borderRadius: '0.75rem', fontSize: '0.8rem', color: 'var(--color-text-muted)', lineHeight: '1.5' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: 'var(--color-brand)', fontWeight: '700', marginBottom: '0.5rem' }}>
                  <ShieldAlert size={16} /> Privacy & Anonymization Engine Active
                </div>
                AquaSentinel implements Differential Privacy (Laplace noise offset) on client coordinate telemetry outputs. Persistent storage of facial bio-metric profiles is completely disabled to guarantee children's safety and regulatory compliance.
              </div>
            </div>
          </div>
        )}

      </main>

      {/* Lightbox details modal overlay */}
      {activeAlert && (
        <div className="lightbox-modal" onClick={() => setActiveAlert(null)}>
          <div className="lightbox-content" onClick={(e) => e.stopPropagation()}>
            <div className="lightbox-header">
              <h2>Alert Details - {activeAlert.person_id}</h2>
              <button className="lightbox-close" onClick={() => setActiveAlert(null)}>
                <Square size={20} style={{ fill: 'currentColor', opacity: 0.8 }} />
              </button>
            </div>
            <div className="lightbox-body">
              <div className="lightbox-img-wrapper">
                <img 
                  src={`/api/alerts/${activeAlert.filename}`} 
                  alt="Expanded snapshot" 
                  className="lightbox-img"
                />
              </div>

              <div className="lightbox-metadata-grid">
                <div>
                  <span className="stat-label">Track Identifier</span>
                  <p style={{ fontSize: '1.1rem', fontWeight: '700', color: '#fff', marginTop: '0.25rem' }}>{activeAlert.person_id}</p>
                </div>
                <div>
                  <span className="stat-label">Threat Severity Level</span>
                  <p style={{ 
                    fontSize: '1.1rem', 
                    fontWeight: '700', 
                    color: activeAlert.level === 'CRITICAL' ? 'var(--color-critical)' : 'var(--color-warning)',
                    marginTop: '0.25rem' 
                  }}>
                    {activeAlert.level}
                  </p>
                </div>
                <div>
                  <span className="stat-label">Drowning Risk Score</span>
                  <p style={{ fontSize: '1.1rem', fontWeight: '700', color: '#fff', marginTop: '0.25rem' }}>
                    {Math.round(activeAlert.risk_score * 100)}%
                  </p>
                </div>
              </div>

              <div style={{ fontSize: '0.85rem', color: 'var(--color-text-muted)', lineHeight: '1.5' }}>
                <span style={{ color: '#fff', fontWeight: '600', display: 'block', marginBottom: '0.25rem' }}>Drowning Analysis Diagnosis:</span>
                The safety system registered a persistent lack of displacement (lateral activity) inside the pool ROI boundary zone matching {activeAlert.person_id} for a duration exceeding warning limits. System triggered winsound hardware beeps and saved a video snapshot frame at {activeAlert.timestamp}.
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
