import winsound
import time
from datetime import datetime

class EnhancedAlertSystem:
    def __init__(self, config):
        self.config = config
        self.alert_cooldown = 30
        self.last_alert_time = 0
        self.alert_history = []
    
    def send_enhanced_alert(self, alert_data):
        """Enhanced alerting for competition"""
        if time.time() - self.last_alert_time < self.alert_cooldown:
            return False
        
        print(f"🚨 ENHANCED ALERT: {alert_data['person_id']} - Risk: {alert_data['risk_score']:.2f}")
        
        # Enhanced audio alerts
        if self.config.get('audio_alerts', True):
            self._trigger_enhanced_audio_alert(alert_data['risk_score'])
        
        # Log alert for competition demonstration
        self._log_competition_alert(alert_data)
        
        self.last_alert_time = time.time()
        return True
    
    def _trigger_enhanced_audio_alert(self, risk_score):
        """Enhanced audio alerts based on risk level"""
        try:
            if risk_score > 0.7:
                # Critical alert - urgent pattern
                for _ in range(3):
                    winsound.Beep(800, 300)
                    time.sleep(0.1)
                    winsound.Beep(1200, 300)
                    time.sleep(0.3)
            elif risk_score > 0.5:
                # High alert - attention pattern
                for _ in range(2):
                    winsound.Beep(1000, 500)
                    time.sleep(0.5)
            else:
                # Medium alert - notification pattern
                winsound.Beep(800, 300)
                time.sleep(0.2)
                winsound.Beep(800, 300)
                
        except Exception as e:
            print(f"Audio alert issue: {e}")
            print("\a" * 3)  # Fallback
    
    def _log_competition_alert(self, alert_data):
        """Log alerts for competition demonstration"""
        log_entry = {
            'timestamp': datetime.now(),
            'person_id': alert_data['person_id'],
            'risk_score': alert_data['risk_score'],
            'explanation': alert_data.get('explanation', ''),
            'frame_count': alert_data.get('frame_count', 0),
            'tracking_duration': alert_data.get('tracking_duration', 0)
        }
        
        self.alert_history.append(log_entry)
        
        # Show alert summary
        print(f"   📊 Alert #{len(self.alert_history)} logged")
        print(f"   ⏰ Time: {log_entry['timestamp'].strftime('%H:%M:%S')}")
        print(f"   📈 Risk: {log_entry['risk_score']:.2f}")
        print(f"   📝 Reason: {log_entry['explanation']}")