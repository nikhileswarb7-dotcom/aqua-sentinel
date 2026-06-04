# utils/alert_system.py
import cv2
import time
import os
import subprocess
from datetime import datetime

class AlertSystem:
    def __init__(self, config):
        self.config = config
        self.last_alert_time = 0
        self.alert_cooldown = 1.0  # Shorter cooldown to allow rapid updates
        self.alert_count = 0
        
    def send_alert(self, person_id, risk_score, bbox, frame, alert_level="CRITICAL"):
        """Send immediate alerts - NO DELAYS"""
        current_time = time.time()
        
        # Cooldown per level
        cooldown = 1.0 if alert_level == "CRITICAL" else 2.5
        if current_time - self.last_alert_time < cooldown:
            return
            
        self.last_alert_time = current_time
        self.alert_count += 1
        
        print(f"🔊 {alert_level} ALERT #{self.alert_count}: Person {person_id} - Risk: {risk_score:.2f}")
        
        # INSTANT audio alert
        if self.config.get('audio_alerts', True):
            self.play_alert_sound(alert_level)
        
        # Visual alert
        self.add_visual_alert(frame, person_id, risk_score, bbox, alert_level)
        
        # Save snapshot
        self.save_alert_snapshot(frame, person_id, risk_score, alert_level)

    def play_alert_sound(self, alert_level):
        """Play alert sound based on severity level"""
        try:
            if alert_level == "CRITICAL":
                # High frequency sharp beep for emergency
                freq = 1500
                duration = 800
            else:
                # Lower frequency warning beep
                freq = 800
                duration = 300
                
            # Method 1: System beep (works instantly on Windows)
            print('\a', end='', flush=True)
            
            # Method 2: winsound for Windows
            try:
                if os.name == 'nt':
                    import winsound
                    winsound.Beep(freq, duration)
                else:
                    # Linux/Mac terminal synth
                    if alert_level == "CRITICAL":
                        os.system('play -nq -t alsa synth 0.8 sine 1500 > /dev/null 2>&1')
                    else:
                        os.system('play -nq -t alsa synth 0.3 sine 800 > /dev/null 2>&1')
            except:
                pass
                
        except Exception as e:
            print(f"🔇 Sound error: {e}")

    def add_visual_alert(self, frame, person_id, risk_score, bbox, alert_level):
        """Add flashing visual alert banner to frame"""
        x1, y1, x2, y2 = bbox
        
        if alert_level == "CRITICAL":
            color = (0, 0, 255)       # Red
            banner_text = f"🚨 DROWNING EMERGENCY! {person_id}"
        else:
            color = (0, 165, 255)     # Orange
            banner_text = f"⚠️ WARNING: INACTIVITY DETECTED! {person_id}"
            
        # Flash colored border around person
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 5)
        
        # Big alert banner background at top
        h, w = frame.shape[:2]
        cv2.rectangle(frame, (0, 40), (w, 100), (0, 0, 0), -1)
        cv2.putText(frame, banner_text, (20, 80), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2)
        
        # Risk score subtext
        risk_text = f"Risk Score: {risk_score:.2f} ({alert_level})"
        cv2.putText(frame, risk_text, (w - 300, 80),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)

    def save_alert_snapshot(self, frame, person_id, risk_score, alert_level):
        """Save alert snapshot to disk"""
        try:
            os.makedirs("alerts", exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"alerts/alert_{person_id}_{timestamp}_{alert_level}_risk{risk_score:.2f}.jpg"
            cv2.imwrite(filename, frame)
        except Exception as e:
            print(f"Failed to save snapshot: {e}")