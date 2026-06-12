# web_server.py
import cv2
import json
import os
import time
import threading
import re
import numpy as np
from datetime import datetime
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Dict, Any

# Import from original code
from main import ChildSafetySystem

app = FastAPI(title="Child Safety Drowning Detection API")

# Enable CORS for frontend Vite Dev Server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Active WebSocket connections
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
            except Exception:
                # Remove stale connection
                pass

manager = ConnectionManager()

def broadcast_status(status_data):
    # Run in event loop helper if needed, but since thread runs synchronously we can push using async helper
    import asyncio
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
    if loop.is_running():
        asyncio.run_coroutine_threadsafe(manager.broadcast(status_data), loop)
    else:
        loop.run_until_complete(manager.broadcast(status_data))

class VideoProcessor:
    def __init__(self):
        self.lock = threading.Lock()
        self.thread = None
        self.running = False
        self.paused = False
        self.video_source = "0"
        self.system = None
        self.current_frame = None
        self.status_data = {
            "status": "stopped",
            "fps": 0,
            "total_alerts": 0,
            "active_tracks": [],
            "current_source": "0",
            "progress": 0.0,
            "frame_count": 0
        }
        self.config_file = "config/system_config.json"
        self.load_config()

    def load_config(self):
        default_config = {
            "email_alerts": False,
            "audio_alerts": True,
            "video_source": "0"
        }
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, "r") as f:
                    self.config = json.load(f)
            except Exception as e:
                print(f"Error loading config: {e}")
                self.config = default_config
        else:
            self.config = default_config
        self.video_source = self.config.get("video_source", "0")

    def save_config(self):
        os.makedirs("config", exist_ok=True)
        try:
            with open(self.config_file, "w") as f:
                json.dump(self.config, f, indent=4)
        except Exception as e:
            print(f"Error saving config: {e}")

    def update_config(self, new_config):
        self.config.update(new_config)
        self.save_config()
        if "video_source" in new_config:
            self.video_source = str(new_config["video_source"])

    def start(self):
        with self.lock:
            if self.running:
                return
            self.running = True
            self.paused = False
            self.thread = threading.Thread(target=self._run_loop, daemon=True)
            self.thread.start()

    def stop(self):
        with self.lock:
            self.running = False
            self.paused = False
        if self.thread:
            self.thread.join(timeout=2.0)
            self.thread = None

    def pause(self):
        with self.lock:
            if self.running:
                self.paused = True
                self.status_data["status"] = "paused"

    def resume(self):
        with self.lock:
            if self.running:
                self.paused = False
                self.status_data["status"] = "running"

    def _run_loop(self):
        print(f"Starting video processing thread with source: {self.video_source}")
        
        # Instantiate child safety system with current configuration
        # Override config email and audio flags on main config passed
        system_config = {
            'email_alerts': self.config.get('email_alerts', False),
            'audio_alerts': self.config.get('audio_alerts', True)
        }
        self.system = ChildSafetySystem(system_config)
        
        # Parse video source
        src = self.video_source
        if src == "0" or src == 0:
            src = 0
            print("Webcam source chosen.")
        else:
            src = src.strip('"\'')
            src = os.path.abspath(src)
            print(f"Video file source chosen: {src}")
            if not os.path.exists(src):
                print(f"Error: video file not found {src}")
                self.running = False
                self.status_data["status"] = "stopped"
                broadcast_status(self.status_data)
                return
                
        cap = cv2.VideoCapture(src)
        if not cap.isOpened():
            print(f"Error: cannot open video source {src}")
            self.running = False
            self.status_data["status"] = "stopped"
            broadcast_status(self.status_data)
            return

        fps = cap.get(cv2.CAP_PROP_FPS)
        if fps <= 0 or np.isnan(fps):
            fps = 30.0
            
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        is_webcam = (src == 0)
        
        self.status_data["status"] = "running"
        self.status_data["current_source"] = str(self.video_source)
        self.status_data["fps"] = fps
        self.system.fps = fps
        
        while self.running:
            if self.paused:
                time.sleep(0.1)
                continue
                
            ret, frame = cap.read()
            if not ret:
                print("Video source completed or disconnected.")
                break
                
            # Draw Pool ROI polygon on the active frame
            if self.system.pool_polygon and len(self.system.pool_polygon) >= 3:
                poly_arr = np.array(self.system.pool_polygon, dtype=np.int32)
                cv2.polylines(frame, [poly_arr], True, (255, 255, 0), 2)
                cv2.putText(frame, "POOL ROI ZONE", (self.system.pool_polygon[0][0], self.system.pool_polygon[0][1] - 5),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 0), 1)
                            
            # Process frame through ChildSafetySystem
            self.system._process_frame(frame)
            
            # Encode frame to JPEG
            ret_jpg, jpeg_buf = cv2.imencode('.jpg', frame)
            if ret_jpg:
                with self.lock:
                    self.current_frame = jpeg_buf.tobytes()
            
            # Update live telemetry data
            active_tracks = []
            for pid, track in self.system.person_tracks.items():
                alert_state = track.get("alert_state", "SAFE")
                
                # Compute approximate risk score if not updated
                warning_inactivity = int(3.0 * fps)
                critical_inactivity = int(7.0 * fps)
                warning_struggle = int(2.5 * fps)
                critical_struggle = int(5.0 * fps)
                warning_horizontal = int(2.0 * fps)
                critical_horizontal = int(5.0 * fps)
                
                inactivity_ratio = track.get('inactivity_frames', 0) / critical_inactivity
                struggle_ratio = track.get('struggle_frames', 0) / critical_struggle
                horizontal_ratio = track.get('horizontal_frames', 0) / critical_horizontal
                
                risk_score = max(inactivity_ratio, struggle_ratio, horizontal_ratio)
                risk_score = min(1.0, max(0.1, risk_score))
                
                active_tracks.append({
                    "id": pid,
                    "status": alert_state,
                    "risk_score": float(f"{risk_score:.2f}"),
                    "in_pool": track.get("last_in_pool", False),
                    "last_seen_frames_ago": self.system.frame_count - track.get("last_seen", 0)
                })
                
            progress = (self.system.frame_count / total_frames * 100) if total_frames > 0 else 0.0
            
            with self.lock:
                self.status_data.update({
                    "total_alerts": self.system.total_alerts,
                    "active_tracks": active_tracks,
                    "progress": float(f"{progress:.1f}"),
                    "frame_count": self.system.frame_count
                })
                
            broadcast_status(self.status_data)
            
            # Yield control to regulate FPS
            if not is_webcam:
                time.sleep(1.0 / fps)
            else:
                time.sleep(0.01)
                
        cap.release()
        with self.lock:
            self.running = False
            self.status_data["status"] = "stopped"
        broadcast_status(self.status_data)
        print("Video processing thread stopped.")

processor = VideoProcessor()

# REST Endpoints
class ControlAction(BaseModel):
    action: str  # start, stop, pause, resume

@app.post("/api/control")
def control_system(data: ControlAction):
    action = data.action.lower()
    if action == "start":
        processor.start()
    elif action == "stop":
        processor.stop()
    elif action == "pause":
        processor.pause()
    elif action == "resume":
        processor.resume()
    else:
        raise HTTPException(status_code=400, detail="Invalid action")
    return {"message": f"Action {action} executed successfully", "status": processor.status_data["status"]}

@app.get("/api/status")
def get_status():
    return processor.status_data

class ConfigModel(BaseModel):
    email_alerts: bool
    audio_alerts: bool
    video_source: str

@app.get("/api/config")
def get_config():
    return processor.config

@app.post("/api/config")
def update_config(data: ConfigModel):
    processor.update_config(data.dict())
    return {"message": "Configuration updated successfully", "config": processor.config}

@app.get("/api/roi")
def get_roi():
    roi_file = "config/pool_roi.json"
    if os.path.exists(roi_file):
        try:
            with open(roi_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Error reading ROI file: {e}")
    return {"pool_polygon": None}

class ROIModel(BaseModel):
    pool_polygon: List[List[int]]

@app.post("/api/roi")
def update_roi(data: ROIModel):
    os.makedirs("config", exist_ok=True)
    roi_file = "config/pool_roi.json"
    try:
        with open(roi_file, 'w') as f:
            json.dump(data.dict(), f, indent=4)
        # Reload ROI in active system if running
        if processor.system:
            processor.system.pool_polygon = data.pool_polygon
        return {"message": "ROI updated successfully", "pool_polygon": data.pool_polygon}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error writing ROI file: {e}")

@app.get("/api/roi_frame")
def get_roi_frame():
    # Capture first frame from current source for drawing ROI
    src = processor.video_source
    if src == "0" or src == 0:
        src = 0
    else:
        src = src.strip('"\'')
        src = os.path.abspath(src)
        if not os.path.exists(src):
            raise HTTPException(status_code=400, detail="Video source path does not exist")
            
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise HTTPException(status_code=500, detail="Cannot open video source")
        
    ret, frame = cap.read()
    cap.release()
    
    if not ret:
        raise HTTPException(status_code=500, detail="Failed to capture frame")
        
    # Return JPEG frame
    ret_jpg, jpeg_buf = cv2.imencode('.jpg', frame)
    if not ret_jpg:
        raise HTTPException(status_code=500, detail="Failed to encode frame")
        
    import io
    return StreamingResponse(io.BytesIO(jpeg_buf.tobytes()), media_type="image/jpeg")

@app.get("/api/video_feed")
def get_video_feed():
    def frame_generator():
        while True:
            # Yield latest frame
            if processor.current_frame:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + processor.current_frame + b'\r\n')
            time.sleep(0.033)  # limit stream to approx 30 FPS
            
    return StreamingResponse(frame_generator(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.get("/api/videos")
def get_videos():
    # List local mp4/avi files in project folder for convenience
    videos = []
    for f in os.listdir("."):
        if f.lower().endswith((".mp4", ".avi", ".mov", ".mkv")):
            videos.append(f)
    return {"videos": videos}

@app.get("/api/alerts")
def get_alerts():
    alerts_dir = "alerts"
    if not os.path.exists(alerts_dir):
        return []
        
    alerts = []
    # Filename structure: alert_{person_id}_{timestamp}_{alert_level}_risk{risk_score}.jpg
    # Example: alert_person_0_20260604_114839_CRITICAL_risk1.00.jpg
    pattern = re.compile(r"alert_(?P<person>[A-Za-z0-9_]+)_(?P<date>\d{8})_(?P<time>\d{6})_(?P<level>[A-Z]+)_risk(?P<risk>[0-9.]+)\.jpg")
    
    for f in os.listdir(alerts_dir):
        if f.lower().endswith((".jpg", ".png", ".jpeg")):
            file_path = os.path.join(alerts_dir, f)
            match = pattern.match(f)
            
            # Default values if regex doesn't match legacy files
            person_id = "unknown"
            timestamp = "Unknown"
            level = "WARNING"
            risk = 0.5
            
            if match:
                person_id = match.group("person")
                date_str = match.group("date")
                time_str = match.group("time")
                level = match.group("level")
                risk = float(match.group("risk"))
                
                try:
                    dt = datetime.strptime(f"{date_str}_{time_str}", "%Y%m%d_%H%M%S")
                    timestamp = dt.strftime("%Y-%m-%d %H:%M:%S")
                except:
                    timestamp = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]} {time_str[:2]}:{time_str[2:4]}:{time_str[4:]}"
            else:
                # Handle alternative naming format (e.g. alert_person_0_20251025_170054.jpg)
                legacy_pattern = re.compile(r"alert_(?P<person>[A-Za-z0-9_]+)_(?P<date>\d{8})_(?P<time>\d{6})\.jpg")
                legacy_match = legacy_pattern.match(f)
                if legacy_match:
                    person_id = legacy_match.group("person")
                    date_str = legacy_match.group("date")
                    time_str = legacy_match.group("time")
                    level = "CRITICAL"
                    risk = 1.0
                    try:
                        dt = datetime.strptime(f"{date_str}_{time_str}", "%Y%m%d_%H%M%S")
                        timestamp = dt.strftime("%Y-%m-%d %H:%M:%S")
                    except:
                        timestamp = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]} {time_str[:2]}:{time_str[2:4]}:{time_str[4:]}"
            
            alerts.append({
                "filename": f,
                "person_id": person_id,
                "timestamp": timestamp,
                "level": level,
                "risk_score": risk,
                "size_bytes": os.path.getsize(file_path)
            })
            
    # Sort alerts by filename desc (which usually keeps it sorted by time desc)
    alerts.sort(key=lambda x: x["filename"], reverse=True)
    return alerts[:100]  # limit to latest 100 for performance

@app.get("/api/alerts/{filename}")
def get_alert_image(filename: str):
    file_path = os.path.join("alerts", filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Alert snapshot not found")
    return FileResponse(file_path)

@app.websocket("/api/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        # Send initial status
        await websocket.send_json(processor.status_data)
        while True:
            # Just keep connection open; we broadcast from processor thread
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)

# Auto-start video processor if config is set to auto-start
if __name__ == "__main__":
    import uvicorn
    # Make sure we start the processor when launching main server
    processor.start()
    uvicorn.run(app, host="0.0.0.0", port=8000)
