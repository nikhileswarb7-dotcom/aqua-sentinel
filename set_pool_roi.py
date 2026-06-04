import cv2
import json
import os
import argparse

# Points of the polygon
pts = []

def click_event(event, x, y, flags, params):
    global pts
    if event == cv2.EVENT_LBUTTONDOWN:
        pts.append((x, y))
        print(f"Point added: ({x}, {y})")

def main():
    global pts
    parser = argparse.ArgumentParser(description="Set Pool ROI for Child Safety System")
    parser.add_argument("--video", type=str, default=None, help="Path to video file")
    args = parser.parse_args()

    video_source = args.video
    
    # If no video is specified, ask for one
    if not video_source:
        print("🏊 POOL ROI CONFIGURATION TOOL")
        print("=" * 60)
        video_source = input("📹 Enter video file path or '0' for webcam (Enter for webcam): ").strip()
        if video_source == "" or video_source == "0":
            video_source = 0
        else:
            video_source = video_source.strip('"\'')
            video_source = os.path.abspath(video_source)
            if not os.path.exists(video_source):
                print(f"❌ Error: File not found: {video_source}")
                return

    cap = cv2.VideoCapture(video_source)
    if not cap.isOpened():
        print(f"❌ Error: Cannot open video source: {video_source}")
        return

    cv2.namedWindow("Define Pool ROI")
    cv2.setMouseCallback("Define Pool ROI", click_event)

    print("\n🎯 INSTRUCTIONS:")
    print("   1. Click on the corners of the pool to define the boundaries (draw a polygon).")
    print("   2. Press 'c' to CLEAR all points.")
    print("   3. Press 's' to SAVE the ROI and exit.")
    print("   4. Press 'q' to QUIT without saving.")
    print("   5. Press 'Space' to advance to the next frame of the video.")
    print("=" * 60)

    # Read first frame
    ret, frame = cap.read()
    if not ret:
        print("❌ Error: Cannot read first frame")
        cap.release()
        return

    while True:
        display_frame = frame.copy()
        
        # Draw lines connecting the points
        if len(pts) > 0:
            for i in range(len(pts)):
                cv2.circle(display_frame, pts[i], 5, (0, 255, 0), -1)
                cv2.putText(display_frame, str(i), (pts[i][0] + 5, pts[i][1] - 5),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 0), 1)
                if i > 0:
                    cv2.line(display_frame, pts[i-1], pts[i], (0, 255, 0), 2)
            
            # Close polygon if there are at least 3 points
            if len(pts) >= 3:
                cv2.line(display_frame, pts[-1], pts[0], (0, 255, 0), 2)

        # Overlay helper instructions on image
        cv2.rectangle(display_frame, (10, 10), (380, 75), (0, 0, 0), -1)
        cv2.putText(display_frame, "Click pool corners to define ROI", (15, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        cv2.putText(display_frame, "S=Save, C=Clear, Q=Quit, Space=Next Frame", (15, 45),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
        cv2.putText(display_frame, f"Points: {len(pts)}", (15, 65),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1)

        cv2.imshow("Define Pool ROI", display_frame)

        key = cv2.waitKey(100) & 0xFF
        
        if key == ord('q'):
            print("🛑 Quit without saving.")
            break
        elif key == ord('c'):
            pts = []
            print("🧹 Cleared points.")
        elif key == ord('s'):
            if len(pts) < 3:
                print("⚠️  Error: You need at least 3 points to define a polygon.")
                continue
                
            # Create config directory if not exists
            os.makedirs("config", exist_ok=True)
            config_data = {
                "pool_polygon": pts
            }
            
            with open("config/pool_roi.json", "w") as f:
                json.dump(config_data, f, indent=4)
                
            print("\n✅ Success! Pool ROI coordinates saved to config/pool_roi.json:")
            print(pts)
            break
        elif key == ord(' '):
            ret, next_frame = cap.read()
            if ret:
                frame = next_frame
                print("🎞️ Advanced to next frame.")
            else:
                print("⚠️  End of video reached.")

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
