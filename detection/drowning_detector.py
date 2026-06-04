# detection/drowning_detector.py
import numpy as np
from collections import deque
import cv2
import time

class DrowningDetector:
    def __init__(self):
        self.person_tracks = {}
        self.alert_log = []
        
    def analyze_behavior(self, person_id, bbox, frame, pool_polygon=None, fps=30.0):
        """
        Analyze behavior of a detected person to check for drowning risk.
        Returns: (should_alert, risk_score, alert_level)
           - alert_level: "SAFE", "WARNING", "CRITICAL"
        """
        x1, y1, x2, y2 = bbox
        h, w = frame.shape[:2]
        current_time = time.time()
        
        # Initialize track if new
        if person_id not in self.person_tracks:
            self.person_tracks[person_id] = {
                'positions': deque(maxlen=300),          # Store up to 10 seconds of positions
                'aspect_ratios': deque(maxlen=90),       # Bbox width/height ratios
                'inactivity_frames': 0,                 # Consecutive frames of no movement
                'struggle_frames': 0,                   # Consecutive frames of splashing in place
                'horizontal_frames': 0,                 # Consecutive frames of floating flat/horizontal
                'missing_frames': 0,                    # Consecutive frames missing from detector
                'last_alert_time': 0,
                'alert_state': "SAFE",
                'first_seen': current_time,
                'last_bbox': bbox,
                'last_in_pool': False,
                'in_pool_history': deque(maxlen=30)     # Rolling history of pool checks to filter splashes
            }
            
        track = self.person_tracks[person_id]
        if 'in_pool_history' not in track:
            track['in_pool_history'] = deque(maxlen=30)
        
        # Reset missing frames since they are seen now
        track['missing_frames'] = 0
        track['last_bbox'] = bbox
        
        # Calculate center of mass
        center = ((x1 + x2) // 2, (y1 + y2) // 2)
        track['positions'].append(center)
        
        # Bounding box aspect ratio (width / height)
        aspect_ratio = (x2 - x1) / max(1, y2 - y1)
        track['aspect_ratios'].append(aspect_ratio)
        
        # 1. Pool ROI Check (determines if person is in water)
        in_pool = True
        if pool_polygon and len(pool_polygon) >= 3:
            poly_arr = np.array(pool_polygon, dtype=np.int32)
            # Check bottom center of bounding box (approx. where they stand/float)
            bottom_center = (center[0], y2)
            # Also check center point for swimmers
            center_in_poly = cv2.pointPolygonTest(poly_arr, center, False) >= 0
            feet_in_poly = cv2.pointPolygonTest(poly_arr, bottom_center, False) >= 0
            in_pool = center_in_poly or feet_in_poly
        else:
            # Fallback: check if the person is inside water context using color/texture
            in_pool = self._check_water_context(frame, bbox)
            
        track['in_pool_history'].append(in_pool)
        
        # Swimmer is considered in the pool if at least 25% of recent frames check positive.
        # This prevents a single frame's splash/bubbles from resetting the drowning timer.
        track['last_in_pool'] = sum(track['in_pool_history']) / len(track['in_pool_history']) >= 0.25
            
        # If the person is not in the pool, they are safe (on the deck)
        if not track['last_in_pool']:
            track['inactivity_frames'] = 0
            track['struggle_frames'] = 0
            track['horizontal_frames'] = 0
            track['alert_state'] = "SAFE"
            return False, 0.1, "SAFE"
            
        # 2. Movement analysis using displacement over a window of 1.5 seconds
        displacement_window = int(1.5 * fps)
        is_inactive = False
        
        if len(track['positions']) >= displacement_window:
            window_positions = list(track['positions'])[-displacement_window:]
            # Calculate max displacement between current position and any position in the window
            max_disp = 0.0
            for pos in window_positions:
                dist = np.sqrt((center[0]-pos[0])**2 + (center[1]-pos[1])**2)
                if dist > max_disp:
                    max_disp = dist
            
            # If maximum translation over 1.5 seconds is less than threshold, person is stationary
            bbox_width = x2 - x1
            threshold = max(12, int(bbox_width * 0.15))
            if max_disp < threshold:
                is_inactive = True
                
        # 3. Active Struggling (Splashing in place)
        is_struggling = False
        ratio_window = int(2.0 * fps)
        if len(track['aspect_ratios']) >= ratio_window:
            ratios = list(track['aspect_ratios'])[-ratio_window:]
            ratio_std = np.std(ratios)
            
            # High aspect ratio variance (splashing arms) but low translation displacement
            if ratio_std > 0.08 and not is_inactive:
                window_positions = list(track['positions'])[-ratio_window:]
                max_disp = 0.0
                for pos in window_positions:
                    dist = np.sqrt((center[0]-pos[0])**2 + (center[1]-pos[1])**2)
                    if dist > max_disp:
                        max_disp = dist
                
                # Struggling but not translating laterally
                if max_disp < 35:
                    is_struggling = True
                    
        # 4. Horizontal Float (Face drowning risk)
        # Bbox is wide (width > height) and person is stationary
        is_horizontal_float = (aspect_ratio > 1.4) and is_inactive

        # Update trackers
        if is_inactive:
            track['inactivity_frames'] += 1
        else:
            track['inactivity_frames'] = max(0, track['inactivity_frames'] - 2)
            
        if is_struggling:
            track['struggle_frames'] += 1
        else:
            track['struggle_frames'] = max(0, track['struggle_frames'] - 2)
            
        if is_horizontal_float:
            track['horizontal_frames'] += 1
        else:
            track['horizontal_frames'] = max(0, track['horizontal_frames'] - 2)
            
        # 5. Calculate Risk Score and Alert Levels based on duration
        # Thresholds (in frames)
        warning_inactivity = int(3.0 * fps)      # 3 seconds (Risky - Level 2)
        critical_inactivity = int(7.0 * fps)     # 7 seconds (Full drowning - Level 3)
        
        warning_struggle = int(2.5 * fps)        # 2.5 seconds (Risky - Level 2)
        critical_struggle = int(5.0 * fps)       # 5 seconds (Full drowning - Level 3)
        
        warning_horizontal = int(2.0 * fps)      # 2 seconds (Risky - Level 2)
        critical_horizontal = int(5.0 * fps)     # 5 seconds (Full drowning - Level 3)
        
        alert_level = "SAFE"
        risk_score = 0.1
        should_alert = False
        
        # Calculate risk score as a ratio of thresholds
        inactivity_ratio = track['inactivity_frames'] / critical_inactivity
        struggle_ratio = track['struggle_frames'] / critical_struggle
        horizontal_ratio = track['horizontal_frames'] / critical_horizontal
        
        risk_score = max(inactivity_ratio, struggle_ratio, horizontal_ratio)
        risk_score = min(1.0, risk_score)
        
        # Decide Alert Level
        if (track['inactivity_frames'] >= critical_inactivity or 
            track['struggle_frames'] >= critical_struggle or 
            track['horizontal_frames'] >= critical_horizontal):
            alert_level = "CRITICAL"  # LEVEL 3
        elif (track['inactivity_frames'] >= warning_inactivity or 
              track['struggle_frames'] >= warning_struggle or 
              track['horizontal_frames'] >= warning_horizontal):
            alert_level = "WARNING"   # LEVEL 2
            
        # Trigger alert if alert level changes or cooldown expires
        if alert_level != "SAFE":
            if track['alert_state'] != alert_level:
                track['alert_state'] = alert_level
                track['last_alert_time'] = current_time
                should_alert = True
                
                # Print specific reason for alert
                reason = "Inactivity"
                if track['horizontal_frames'] >= warning_horizontal:
                    reason = "Horizontal Float"
                elif track['struggle_frames'] >= warning_struggle:
                    reason = "Active Struggle"
                    
                print(f"🚨 {alert_level} ALERT ({reason}): {person_id} - Risk: {risk_score:.2f} - "
                      f"Inactive: {track['inactivity_frames']/fps:.1f}s | "
                      f"Struggling: {track['struggle_frames']/fps:.1f}s | "
                      f"Horizontal: {track['horizontal_frames']/fps:.1f}s")
            elif current_time - track['last_alert_time'] > 1.5:
                track['last_alert_time'] = current_time
                should_alert = True
        else:
            if track['alert_state'] != "SAFE":
                print(f"✅ Alert cleared: {person_id} is safe and moving")
            track['alert_state'] = "SAFE"
            
        return should_alert, risk_score, alert_level

    def handle_missing_person(self, person_id, frame, pool_polygon=None, fps=30.0):
        """
        Handle a person who was not detected in the current frame.
        If they disappeared inside the pool, track them as potentially submerged (LEVEL 3).
        """
        if person_id not in self.person_tracks:
            return False, 0.0, "SAFE", None
            
        track = self.person_tracks[person_id]
        
        # If they were already SAFE when they disappeared, or not in the pool, ignore
        if track['alert_state'] == "SAFE" and not track.get('last_in_pool', False):
            return False, 0.0, "SAFE", None
            
        # Increment missing frames
        track['missing_frames'] += 1
        
        last_bbox = track.get('last_bbox')
        if not last_bbox:
            return False, 0.0, "SAFE", None
            
        last_in_pool = track.get('last_in_pool', False)
        if not last_in_pool:
            return False, 0.0, "SAFE", None
            
        # Thresholds for missing alert
        warning_missing = int(2.0 * fps)     # 2 seconds missing -> Warning
        critical_missing = int(5.0 * fps)    # 5 seconds missing -> Critical Submersion
        
        should_alert = False
        alert_level = "SAFE"
        risk_score = 0.1
        current_time = time.time()
        
        if track['missing_frames'] >= critical_missing:
            alert_level = "CRITICAL"
            risk_score = 1.0
            
            if track['alert_state'] != "CRITICAL":
                track['alert_state'] = "CRITICAL"
                track['last_alert_time'] = current_time
                should_alert = True
                print(f"🚨 CRITICAL ALERT (SUBMERGED): {person_id} has disappeared inside pool for {track['missing_frames']/fps:.1f}s!")
            elif current_time - track['last_alert_time'] > 1.5:
                track['last_alert_time'] = current_time
                should_alert = True
        elif track['missing_frames'] >= warning_missing:
            alert_level = "WARNING"
            risk_score = 0.5
            
            if track['alert_state'] == "SAFE":
                track['alert_state'] = "WARNING"
                track['last_alert_time'] = current_time
                should_alert = True
                print(f"⚠️ WARNING ALERT (MISSING): {person_id} is missing inside pool for {track['missing_frames']/fps:.1f}s!")
                
        return should_alert, risk_score, alert_level, last_bbox

    def _check_water_context(self, frame, bbox):
        """
        Adaptive water detector that works for both color and grayscale/night-vision.
        Checks for texture smoothness (low Laplacian variance) or blue/green color presence.
        """
        try:
            x1, y1, x2, y2 = bbox
            h, w = frame.shape[:2]
            
            # Swimmers are surrounded by water. Sample lower 30% of bbox + 50px below feet
            box_h = y2 - y1
            start_y = int(y1 + box_h * 0.7)
            end_y = min(h - 1, y2 + 50)
            
            if start_y >= end_y:
                return False
                
            region = frame[start_y:end_y, max(0, x1-10):min(w, x2+10)]
            if region.size == 0:
                return False
                
            # 1. Texture Check (smoothness - works for grayscale, night vision, and low-saturation pools)
            gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
            var = cv2.Laplacian(gray, cv2.CV_64F).var()
            is_smooth = var < 180.0  # Water is typically very smooth (low variance)
            
            # 2. Color Check (blue/green pool water)
            hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
            hues = hsv[:, :, 0]
            sats = hsv[:, :, 1]
            vals = hsv[:, :, 2]
            
            active_mask = (sats > 20) & (vals > 20)
            is_blue_green = False
            if np.sum(active_mask) > 0:
                pool_color_mask = active_mask & ((hues >= 35) & (hues <= 135))
                ratio = np.sum(pool_color_mask) / np.sum(active_mask)
                is_blue_green = ratio > 0.15  # 15% threshold is more robust for desaturated pools
                
            return is_smooth or is_blue_green
        except Exception:
            return False