# cam.py

import cv2
import mediapipe as mp
from picamera2 import Picamera2
import numpy as np
import time

class GestureRecognition:
    def __init__(self, picam2_instance = None, reminder_time = 30):
        self.picam2 = picam2_instance
        self.mp_hands = mp.solutions.hands
        self.mp_face_mesh = mp.solutions.face_mesh
        self.timeout = reminder_time
        self.mp_drawing = mp.solutions.drawing_utils
        self.drawing_spec = self.mp_drawing.DrawingSpec(thickness=1, circle_radius=1)
        self.LIPS_CONNECTIONS = self.mp_face_mesh.FACEMESH_LIPS
        self.FINGER_TIPS = [
            self.mp_hands.HandLandmark.INDEX_FINGER_TIP,
            self.mp_hands.HandLandmark.MIDDLE_FINGER_TIP,
            self.mp_hands.HandLandmark.RING_FINGER_TIP,
            self.mp_hands.HandLandmark.PINKY_TIP
        ]
        self.hands = None
        self.face_mesh = None

    def initialize_models(self):
        """
        Initialize MediaPipe Hands and Face Mesh models.
        This is a one-time setup and does not start the camera.
        """
        try:
            self.hands = self.mp_hands.Hands(
                static_image_mode=False,
                max_num_hands=1,
                min_detection_confidence=0.7,
                min_tracking_confidence=0.5
            )
            self.face_mesh = self.mp_face_mesh.FaceMesh(
                static_image_mode=False,
                max_num_faces=1,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5
            )
            self.picam2.configure(self.picam2.create_preview_configuration(main={"format": 'XRGB8888', "size": (640, 480)}))
            print("MediaPipe models configured. Camera is ready to start.")
            return True
        except Exception as e:
            print(f"Error initializing models: {e}")
            return False

    def is_finger_near_lips(self, hand_landmarks, face_landmarks, frame_width, frame_height):
        if not hand_landmarks or not face_landmarks:
            return False

        finger_tip_coords = [(l.x, l.y) for i, l in enumerate(hand_landmarks.landmark) if i in [4, 8, 12, 16, 20]]
        lip_coords = [(l.x, l.y) for l in face_landmarks.landmark]
        
        for finger_x, finger_y in finger_tip_coords:
            for lip_x, lip_y in lip_coords:
                distance = np.sqrt((finger_x - lip_x)**2 + (finger_y - lip_y)**2)
                if distance < 0.05:
                    return True
        return False

    def gesture_recognition(self):
        """
        Starts the camera for a single recognition session.
        """
        print("Starting camera for gesture recognition...")
        self.picam2.start()
        start_time = time.time()
        
        try:
            while True:
                frame = self.picam2.capture_array()
                frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGBA2BGR)
                frame_bgr = cv2.flip(frame_bgr, 1)
                
                frame_height, frame_width, _ = frame_bgr.shape

                frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                hand_results = self.hands.process(frame_rgb)
                face_results = self.face_mesh.process(frame_rgb)
                
                status_message = "No Hand or Face Detected"

                if hand_results.multi_hand_landmarks and face_results.multi_face_landmarks:
                    hand_landmarks = hand_results.multi_hand_landmarks[0]
                    face_landmarks = face_results.multi_face_landmarks[0]

                    self.mp_drawing.draw_landmarks(frame_bgr, hand_landmarks, self.mp_hands.HAND_CONNECTIONS)
                    self.mp_drawing.draw_landmarks(frame_bgr, face_landmarks, self.LIPS_CONNECTIONS, self.drawing_spec, self.drawing_spec)

                    if self.is_finger_near_lips(hand_landmarks, face_landmarks, frame_width, frame_height):
                        status_message = "Medicine Taken!"
                        print("Medicine taking gesture detected!")
                        cv2.putText(frame_bgr, status_message, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                        cv2.imshow('Gesture Recognition', frame_bgr)
                        cv2.waitKey(1)
                        return True
                    else:
                        status_message = "Hand and Face Detected"
                elif hand_results.multi_hand_landmarks:
                    status_message = "Hand Detected"
                elif face_results.multi_face_landmarks:
                    status_message = "Face Detected"

                cv2.putText(frame_bgr, status_message, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                cv2.imshow('Gesture Recognition', frame_bgr)
                
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    print("Exiting due to 'q' key press.")
                    return False

                if time.time() - start_time > self.timeout:
                    print("Time's up! Breaking the loop.")
                    return False
        
        except Exception as e:
            print(f"Error during gesture recognition: {e}")
            return False
            
        finally:
            print("Stopping camera and cleaning up OpenCV windows...")
            self.picam2.stop()
            cv2.destroyAllWindows()
            if self.hands:
                self.hands.close()
            if self.face_mesh:
                self.face_mesh.close()