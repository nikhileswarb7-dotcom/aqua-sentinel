import cv2
import time
import os
import json
import sys
import numpy as np
from detection.person_detector import PersonDetector
from detection.drowning_detector import DrowningDetector
from utils.alert_system import AlertSystem

class ChildSafetySystem:
    def __init__(self, config):
        self.config = config
        print("Initializing Child Safety System...")
        self.person_detector = PersonDetector()
        self.drowning_detector = DrowningDetector()
        self.alert_system = AlertSystem(config)
        
        self.person_counter = 0
        self.confirmed_persons = set()
        self.frame_count = 0
        self.person_tracks = {}
        self.total_alerts = 0
        self.fps = 30.0
        self.frame_width = 640
        self.frame_height = 480
        self.confirm_frames = 20
        
        # Load Pool ROI if configured
        self.pool_polygon = None
        self.roi_file = "config/pool_roi.json"
        if os.path.exists(self.roi_file):
            try:
                with open(self.roi_file, 'r') as f:
                    config_data = json.load(f)
                    self.pool_polygon = config_data.get("pool_polygon", None)
                if self.pool_polygon:
                    print(f"✅ Pool ROI loaded successfully! ({len(self.pool_polygon)} vertices)")
            except Exception as e:
                print(f"⚠️  Failed to load Pool ROI config: {e}")
        else:
            print("⚠️  No Pool ROI config found. Swimmers will be tracked across the entire frame.")
            print("   (You can run 'python set_pool_roi.py' to draw pool boundaries)")
        
    def process_video_stream(self, video_source):
        """Process video stream from camera or file"""
        try:
            # Handle webcam vs file input
            if video_source == 0 or video_source == "0":
                print("📹 Using webcam (index 0)")
                video_source = 0
            else:
                # Clean file path
                if isinstance(video_source, str):
                    video_source = video_source.strip('"\'')
                    video_source = os.path.abspath(video_source)
                    print(f"📹 Using video file: {os.path.basename(video_source)}")
            
            print(f"Opening video source: {video_source}")
            
            cap = cv2.VideoCapture(video_source)
            if not cap.isOpened():
                print(f"❌ Error: Cannot open video source {video_source}")
                print("   For webcam: Make sure camera is connected and not in use by another app")
                print("   For file: Check if file exists and format is supported")
                return
            
            # Get video properties
            fps = cap.get(cv2.CAP_PROP_FPS)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            
            if width > 0:
                self.frame_width = width
            if height > 0:
                self.frame_height = height
                
            if fps <= 0 or np.isnan(fps):
                fps = 30.0
            self.fps = fps
            
            # Handle webcam (infinite frames)
            is_webcam = video_source == 0
            if is_webcam:
                total_frames = 0
                duration = "Live"
            else:
                duration = total_frames / fps if fps > 0 else 0
            
            print(f"✅ Video opened successfully!")
            print(f"   📊 Resolution: {width}x{height}")
            if is_webcam:
                print(f"   ⏱️  Mode: Live Webcam")
            else:
                print(f"   ⏱️  Duration: {duration:.1f}s, Frames: {total_frames}")
            print(f"   🎞️  FPS: {fps:.1f}")

            print("\n🎯 Starting monitoring...")
            print("   Press 'q' to quit, 'p' to pause, 's' to skip when paused")
            print("=" * 60)
            
            paused = False
            processed_frames = 0
            start_time = time.time()
            last_log_time = start_time
            
            while True:
                if not paused:
                    ret, frame = cap.read()
                    if not ret:
                        if is_webcam:
                            print("❌ Cannot read from webcam. Check camera connection.")
                        else:
                            print("\n" + "=" * 60)
                            print("📹 Video processing completed!")
                            print(f"   Total frames processed: {self.frame_count}")
                            print(f"   Persons detected: {len(self.confirmed_persons)}")
                            print(f"   Alerts triggered: {self.total_alerts}")
                            print("=" * 60)
                        break
                    
                    # Draw Pool ROI polygon on the active frame
                    if self.pool_polygon and len(self.pool_polygon) >= 3:
                        poly_arr = np.array(self.pool_polygon, dtype=np.int32)
                        cv2.polylines(frame, [poly_arr], True, (255, 255, 0), 2)
                        cv2.putText(frame, "POOL ROI ZONE", (self.pool_polygon[0][0], self.pool_polygon[0][1] - 5),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 0), 1)

                    # Process frame
                    self._process_frame(frame)
                    processed_frames += 1
                    
                    # Display with status info
                    display_frame = self._add_status_overlay(frame, processed_frames, total_frames, is_webcam)
                    cv2.imshow('Child Safety System - Drowning Detection', display_frame)
                
                # Handle keys
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    print("\n🛑 User requested shutdown")
                    break
                elif key == ord('p'):
                    paused = not paused
                    status = "⏸️  PAUSED" if paused else "▶️ RESUMED"
                    print(f"   {status}")
                elif key == ord('s') and paused:
                    # Skip one frame when paused
                    ret, frame = cap.read()
                    if ret:
                        # Draw Pool ROI
                        if self.pool_polygon and len(self.pool_polygon) >= 3:
                            poly_arr = np.array(self.pool_polygon, dtype=np.int32)
                            cv2.polylines(frame, [poly_arr], True, (255, 255, 0), 2)
                            
                        self._process_frame(frame)
                        processed_frames += 1
                        display_frame = self._add_status_overlay(frame, processed_frames, total_frames, is_webcam)
                        cv2.imshow('Child Safety System - Drowning Detection', display_frame)
                
                # Log progress
                current_time = time.time()
                log_interval = 5.0 if is_webcam else 2.0
                if current_time - last_log_time > log_interval:
                    if is_webcam:
                        current_fps = processed_frames / (current_time - start_time) if (current_time - start_time) > 0 else 0
                        print(f"📹 Live: FPS: {current_fps:4.1f} | Persons: {len(self.confirmed_persons)} | Alerts: {self.total_alerts}", end='\r')
                    else:
                        progress = (processed_frames / total_frames * 100) if total_frames > 0 else 0
                        current_fps = processed_frames / (current_time - start_time) if (current_time - start_time) > 0 else 0
                        print(f"📈 Progress: {progress:5.1f}% | FPS: {current_fps:4.1f} | Alerts: {self.total_alerts}", end='\r')
                    last_log_time = current_time
                    processed_frames = 0
                    start_time = current_time
        
        except Exception as e:
            print(f"\n❌ Error: {e}")
        finally:
            cap.release()
            cv2.destroyAllWindows()
            print("\n✅ System shutdown complete")
    
    def _add_status_overlay(self, frame, current_frame, total_frames, is_webcam):
        """Add status information overlay to the frame"""
        overlay = frame.copy()
        height, width = frame.shape[:2]
        
        # Add semi-transparent status bar at top
        status_bar = overlay[0:40, 0:width]
        cv2.rectangle(overlay, (0, 0), (width, 40), (0, 0, 0), -1)
        cv2.addWeighted(status_bar, 0.7, overlay[0:40, 0:width], 0.3, 0, overlay[0:40, 0:width])
        
        # Add status text
        if is_webcam:
            status_text = f"LIVE WEBCAM | Persons: {len(self.confirmed_persons)} | Alerts: {self.total_alerts}"
        else:
            progress = (current_frame / total_frames * 100) if total_frames > 0 else 0
            status_text = f"Frame: {current_frame}/{total_frames} ({progress:.1f}%) | Persons: {len(self.confirmed_persons)} | Alerts: {self.total_alerts}"
        
        cv2.putText(overlay, status_text, (10, 25), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        # Add controls help at bottom
        help_text = "Controls: Q=Quit, P=Pause, S=Skip(when paused)"
        cv2.putText(overlay, help_text, (10, height - 10), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
        
        return overlay

    def _process_frame(self, frame):
        # Detect persons
        persons = self.person_detector.detect_persons(frame)
        
        # Quick log only occasionally
        if persons and self.frame_count % 30 == 0:
            print(f"   👥 Detected {len(persons)} person(s)")
        
        alert_triggered_this_frame = False
        seen_ids = set()
        matched_in_frame = set()
        
        for person in persons:
            # Assign ID based on position (simple tracking)
            person_id = self._assign_person_id(person['bbox'], matched_in_frame)
            seen_ids.add(person_id)
            matched_in_frame.add(person_id)
            
            track = self.person_tracks[person_id]
            
            # If the track is still pending confirmation (avoiding ghost detections)
            if track['frames_seen'] < self.confirm_frames:
                # Draw a subtle grey pending box
                cv2.rectangle(frame, (person['bbox'][0], person['bbox'][1]), 
                              (person['bbox'][2], person['bbox'][3]), (128, 128, 128), 1)
                cv2.putText(frame, f"{person_id}: DETECTING...", (person['bbox'][0]+5, person['bbox'][1]-5), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (128, 128, 128), 1)
                continue
                
            # Track is confirmed, add to confirmed persons set
            self.confirmed_persons.add(person_id)
            
            # Analyze for drowning risk (only for confirmed tracks)
            should_alert, risk_score, alert_level = self.drowning_detector.analyze_behavior(
                person_id, person['bbox'], frame, pool_polygon=self.pool_polygon, fps=self.fps
            )
            
            # Visual feedback
            self._draw_detection(frame, person['bbox'], risk_score, person_id, alert_level)
            
            # Trigger alert if drowning
            if should_alert:
                if not alert_triggered_this_frame:  # Prevent multiple alerts per frame
                    self.total_alerts += 1
                    print(f"\n🚨🚨🚨 {alert_level} ALERT #{self.total_alerts}!")
                    print(f"   Person: {person_id}")
                    print(f"   Risk Score: {risk_score:.2f}")
                    
                    # Send alert
                    self.alert_system.send_alert(person_id, risk_score, person['bbox'], frame, alert_level)
                    alert_triggered_this_frame = True
                    
        # Check for missing/submerged persons
        active_track_ids = list(self.person_tracks.keys())
        for person_id in active_track_ids:
            track = self.person_tracks[person_id]
            last_seen_ago = self.frame_count - track['last_seen']
            
            # If they were not seen in this frame
            if person_id not in seen_ids:
                # If they disappeared before being confirmed, delete them silently
                if track['frames_seen'] < self.confirm_frames:
                    if last_seen_ago > 5:
                        del self.person_tracks[person_id]
                    continue
                    
                # If they were confirmed, track them as missing for up to 10 seconds (300 frames)
                if last_seen_ago < 300:
                    should_alert, risk_score, alert_level, last_bbox = self.drowning_detector.handle_missing_person(
                        person_id, frame, pool_polygon=self.pool_polygon, fps=self.fps
                    )
                    
                    if last_bbox:
                        self._draw_missing_detection(frame, last_bbox, risk_score, person_id, alert_level)
                        
                        if should_alert:
                            if not alert_triggered_this_frame:
                                self.total_alerts += 1
                                print(f"\n🚨🚨🚨 {alert_level} ALERT (SUBMERGED/MISSING) #{self.total_alerts}!")
                                print(f"   Person: {person_id}")
                                
                                self.alert_system.send_alert(person_id, risk_score, last_bbox, frame, alert_level)
                                alert_triggered_this_frame = True
                else:
                    # Clean up old tracks to free memory and prevent infinite alerts
                    del self.person_tracks[person_id]
        
        self.frame_count += 1
        
    def _assign_person_id(self, bbox, matched_in_frame):
        x1, y1, x2, y2 = bbox
        center_x, center_y = (x1 + x2) // 2, (y1 + y2) // 2
        
        best_pid = None
        best_dist = float('inf')
        
        # Large matching distance optimized for swimming pools to merge tracks after submersions.
        # Scales dynamically with the video frame width.
        box_w = x2 - x1
        max_dist = max(int(self.frame_width * 0.45), int(box_w * 3.0))
        
        # Find closest match within distance threshold
        for pid, track in self.person_tracks.items():
            if pid in matched_in_frame:
                continue  # Avoid matching multiple detections to the same ID in a single frame
                
            prev_x, prev_y = track['last_position']
            distance = ((center_x - prev_x) ** 2 + (center_y - prev_y) ** 2) ** 0.5
            
            if distance < max_dist and distance < best_dist:
                best_dist = distance
                best_pid = pid
                
        if best_pid:
            track = self.person_tracks[best_pid]
            track['last_position'] = (center_x, center_y)
            track['last_seen'] = self.frame_count
            track['frames_seen'] = track.get('frames_seen', 0) + 1
            return best_pid
        
        # New unconfirmed track
        new_id = f"person_{self.person_counter}"
        self.person_tracks[new_id] = {
            'last_position': (center_x, center_y),
            'last_seen': self.frame_count,
            'frames_seen': 1
        }
        self.person_counter += 1
        return new_id
    
    def _draw_detection(self, frame, bbox, risk_score, person_id, alert_level):
        x1, y1, x2, y2 = bbox
        
        # Choose color and status text based on alert_level
        if alert_level == "CRITICAL":
            color = (0, 0, 255)       # Red - critical risk
            status = "CRITICAL"
            thickness = 3
        elif alert_level == "WARNING":
            color = (0, 165, 255)     # Orange - warning risk
            status = "WARNING"
            thickness = 2
        else:
            color = (0, 255, 0)       # Green - safe
            status = "SAFE"
            thickness = 2
        
        # Draw bounding box
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)
        
        # Draw info panel
        info_text = f"{person_id}: {status} ({risk_score:.2f})"
        text_size = cv2.getTextSize(info_text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)[0]
        cv2.rectangle(frame, (x1, y1-30), (x1+text_size[0]+10, y1), color, -1)
        cv2.putText(frame, info_text, (x1+5, y1-10), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    def _draw_missing_detection(self, frame, bbox, risk_score, person_id, alert_level):
        x1, y1, x2, y2 = bbox
        
        if alert_level == "CRITICAL":
            color = (0, 0, 255)       # Red
            status = "SUBMERGED!"
            thickness = 2
        elif alert_level == "WARNING":
            color = (0, 165, 255)     # Orange
            status = "MISSING"
            thickness = 1
        else:
            return  # Don't draw if safe
            
        # Draw double border for missing/submerged person
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)
        cv2.rectangle(frame, (x1+3, y1+3), (x2-3, y2-3), (255, 255, 255), 1)
        
        info_text = f"{person_id}: {status} ({risk_score:.2f})"
        text_size = cv2.getTextSize(info_text, cv2.FONT_HERSHEY_SIMPLEX, 0.4, 1)[0]
        cv2.rectangle(frame, (x1, y1-25), (x1+text_size[0]+10, y1), color, -1)
        cv2.putText(frame, info_text, (x1+5, y1-10), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

# Configuration
config = {
    'email_alerts': False,
    'audio_alerts': True,
}

def main():
    print("=" * 60)
    print("🏊 CHILD SAFETY SYSTEM - DROWNING DETECTION")
    print("=" * 60)
    
    # Ask for video source
    if len(sys.argv) > 1:
        video_source = sys.argv[1].strip()
    else:
        video_source = input("📹 Enter video file path or '0' for webcam (Enter for webcam): ").strip()
    
    if video_source == "":
        video_source = 0
        print("   Using default webcam (index 0)")
    elif video_source == "0":
        video_source = 0
        print("   Using webcam (index 0)")
    else:
        # It's a file path
        video_source = video_source.strip('"\'')
        video_source = os.path.abspath(video_source)
        print(f"   Using video file: {os.path.basename(video_source)}")
        
        if not os.path.exists(video_source):
            print(f"❌ Error: File not found: {video_source}")
            return
    
    print("\n🎯 Initializing system...")
    system = ChildSafetySystem(config)
    system.process_video_stream(video_source)

if __name__ == "__main__":
    main()