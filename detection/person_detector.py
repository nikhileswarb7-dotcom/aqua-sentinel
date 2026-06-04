import cv2
import numpy as np
import os
import urllib.request

try:
    from ultralytics import YOLO
    HAS_ULTRALYTICS = True
except ImportError:
    HAS_ULTRALYTICS = False

class PersonDetector:
    def __init__(self):
        self.use_yolo = HAS_ULTRALYTICS
        
        # Create models directory if it doesn't exist
        os.makedirs("models", exist_ok=True)
        
        if self.use_yolo:
            print("Loading YOLOv8 person detection model...")
            try:
                import torch
                # Limit PyTorch to 2 threads on CPU to prevent Windows OpenMP deadlocks/latency conflicts with OpenCV
                torch.set_num_threads(2)
                
                # Load or download YOLOv8 nano model
                self.net = YOLO("models/yolov8n.pt")
                print("YOLOv8 model loaded successfully!")
                
                # Warm up PyTorch & YOLOv8 kernels on a blank frame to prevent latency on the first real camera frame
                print("Warming up YOLOv8 detector...")
                warmup_frame = np.zeros((320, 320, 3), dtype=np.uint8)
                self.net(warmup_frame, classes=[0], verbose=False, imgsz=320)
                print("Warmup complete!")
                return
            except Exception as e:
                print(f"Failed to load YOLOv8: {e}. Falling back to Caffe model.")
                self.use_yolo = False

        print("Loading legacy MobileNetSSD Caffe model...")
        # Download MobileNetSSD model files if they don't exist
        self.model_url = "https://raw.githubusercontent.com/chuanqi305/MobileNet-SSD/master/mobilenet_iter_73000.caffemodel"
        self.config_url = "https://raw.githubusercontent.com/chuanqi305/MobileNet-SSD/master/deploy.prototxt"
        
        self.model_file = "models/mobilenet_iter_73000.caffemodel"
        self.config_file = "models/deploy.prototxt"
        
        # Download model files if they don't exist
        if not os.path.exists(self.model_file):
            print("Downloading model file...")
            urllib.request.urlretrieve(self.model_url, self.model_file)
        
        if not os.path.exists(self.config_file):
            print("Downloading config file...")
            urllib.request.urlretrieve(self.config_url, self.config_file)
        
        # Load the model
        self.caffe_net = cv2.dnn.readNetFromCaffe(self.config_file, self.model_file)
        
        # Use CPU
        self.caffe_net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self.caffe_net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        
        self.class_names = ['background', 'aeroplane', 'bicycle', 'bird', 'boat',
                           'bottle', 'bus', 'car', 'cat', 'chair', 'cow', 'diningtable',
                           'dog', 'horse', 'motorbike', 'person', 'pottedplant',
                           'sheep', 'sofa', 'train', 'tvmonitor']
        
        print("Legacy Caffe model loaded successfully!")
        
    def detect_persons(self, frame):
        raw_persons = []
        if self.use_yolo:
            try:
                # Run YOLOv8 detection with imgsz=320 for extreme speed on CPU
                results = self.net(frame, classes=[0], verbose=False, imgsz=320)
                if results and len(results) > 0:
                    boxes = results[0].boxes
                    for box in boxes:
                        # Bounding box coordinates
                        xyxy = box.xyxy[0].cpu().numpy()
                        x1, y1, x2, y2 = map(int, xyxy)
                        confidence = float(box.conf[0].cpu().numpy())
                        
                        # Filter low confidence detections before NMS
                        if confidence > 0.20:
                            raw_persons.append({
                                'bbox': (x1, y1, x2, y2),
                                'score': confidence
                            })
            except Exception as e:
                print(f"YOLO detection error: {e}")
        else:
            # Fallback to Caffe MobileNetSSD
            try:
                (h, w) = frame.shape[:2]
                
                # Preprocess frame for MobileNetSSD
                blob = cv2.dnn.blobFromImage(cv2.resize(frame, (300, 300)), 0.007843, 
                                            (300, 300), 127.5)
                self.caffe_net.setInput(blob)
                detections = self.caffe_net.forward()
                
                for i in range(detections.shape[2]):
                    confidence = detections[0, 0, i, 2]
                    
                    # Filter for person class (class_id = 15) and confidence
                    class_id = int(detections[0, 0, i, 1])
                    if class_id == 15 and confidence > 0.20:
                        box = detections[0, 0, i, 3:7] * np.array([w, h, w, h])
                        (x1, y1, x2, y2) = box.astype("int")
                        
                        x1 = max(0, x1)
                        y1 = max(0, y1)
                        x2 = min(w, x2)
                        y2 = min(h, y2)
                        
                        raw_persons.append({
                            'bbox': (x1, y1, x2, y2),
                            'score': float(confidence)
                        })
            except Exception as e:
                print(f"Legacy detection error: {e}")

        if not raw_persons:
            return []

        # Apply cv2.dnn.NMSBoxes to suppress overlapping duplicate detections
        bboxes = []
        scores = []
        for p in raw_persons:
            x1, y1, x2, y2 = p['bbox']
            bboxes.append([x1, y1, x2 - x1, y2 - y1])
            scores.append(p['score'])

        indices = cv2.dnn.NMSBoxes(bboxes, scores, score_threshold=0.35, nms_threshold=0.30)

        filtered_persons = []
        if len(indices) > 0:
            for idx in indices:
                # Handle return types of NMSBoxes in different OpenCV versions
                if isinstance(idx, (list, np.ndarray)):
                    idx = idx[0]
                filtered_persons.append(raw_persons[idx])

        return filtered_persons