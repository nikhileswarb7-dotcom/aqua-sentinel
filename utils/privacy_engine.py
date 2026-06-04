import numpy as np

class PrivacyEngine:
    def __init__(self):
        self.epsilon = 1.5  # Differential privacy parameter
        self.sensitivity = 1.0
    
    def anonymize_detection_data(self, persons_data):
        """Apply differential privacy to detection data"""
        anonymized_data = {}
        
        for person_id, data in persons_data.items():
            # Add calibrated noise for differential privacy
            noisy_bbox = self._add_noise_to_bbox(data['bbox'])
            noisy_confidence = self._add_noise_to_confidence(data['confidence'])
            
            anonymized_data[person_id] = {
                'bbox': noisy_bbox,
                'confidence': noisy_confidence,
                'age_group': data.get('age_group', 'unknown'),
                'track_id': f"anon_{hash(person_id) % 10000:04d}"  # Pseudonymized
            }
        
        return anonymized_data
    
    def _add_noise_to_bbox(self, bbox):
        """Add Laplace noise for differential privacy"""
        scale = self.sensitivity / self.epsilon
        noise = np.random.laplace(0, scale, 4)
        return np.clip(bbox + noise, 0, 1)  # Normalized coordinates
    
    def ensure_compliance(self, data):
        """Ensure GDPR/COPPA/BIPA compliance"""
        compliance_checks = {
            'no_persistent_storage': not self._is_persistent(data),
            'no_biometric_data': not self._contains_biometrics(data),
            'minimal_data': self._is_minimal_data(data),
            'purpose_limitation': self._has_valid_purpose(data)
        }
        
        return all(compliance_checks.values())