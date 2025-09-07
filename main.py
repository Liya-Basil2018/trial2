# main.py

import schedule
import time
from datetime import datetime
from gpiozero import Servo, LED
import os
import threading
from picamera2 import Picamera2
import cv2

import cam
import firebase_admin
from firebase_admin import credentials
from firebase_admin import firestore
from TTS_Alert import TTSController

SERVICE_ACCOUNT_KEY_PATH = "/home/liya/project/trial1/smartmed.json"
try:
    cred = credentials.Certificate(SERVICE_ACCOUNT_KEY_PATH)
    firebase_admin.initialize_app(cred)
    db = firestore.client()
    print("Firebase initialized successfully.")
except Exception as e:
    print(f"Error initializing Firebase: {e}")
    print("Please ensure your service account key path is correct and the file exists.")
    print("Exiting script as Firebase is required for scheduling and logging.")
    exit()

picam2 = Picamera2()
from gpiozero.pins.pigpio import PiGPIOFactory
try:
    factory = PiGPIOFactory()
    print("Successfully connected to pigpiod via PiGPIOFactory.")
except Exception as e:
    print(f"WARNING: Could not connect to pigpiod daemon: {e}")
    print("PWM operations (like servo control) might fall back to software PWM, causing jitter.")
    print("Ensure 'sudo pigpiod' is running and enabled on boot.")
    factory = None

servo = Servo(18, min_pulse_width=0.5/1000, max_pulse_width=2.5/1000, pin_factory=factory)
servo.min()
print("Servo initialized to minimum (closed) position.")

LED_PINS = {
    "morning": LED(23, pin_factory=factory),
    "lunchtime": LED(24, pin_factory=factory),
    "bedtime": LED(25, pin_factory=factory)
}

REMINDER_DURATION_SECONDS = 30

def log_medication_event(dose_name, status, message):
    try:
        events_collection = db.collection('medication_events')
        events_collection.add({
            'dose_name': dose_name,
            'status': status,
            'message': message,
            'timestamp': firestore.SERVER_TIMESTAMP
        })
        print(f"Event logged to Firestore: {message}")
    except Exception as e:
        print(f"Error logging event to Firestore: {e}")

def open_lid():
    print("Opening medicine box lid to maximum position...")
    servo.max()
    time.sleep(1)
    print("Lid is open.")

def close_lid():
    print("Closing medicine box lid...")
    servo.min()
    time.sleep(1)
    print("Lid is closed.")

def blink_led_non_blocking(led_object, stop_event):
    while not stop_event.is_set():
        led_object.on()
        time.sleep(0.5)
        led_object.off()
        time.sleep(0.5)
    led_object.off()
    print(f"LED on GPIO {led_object.pin} stopped blinking.")

def medicine_time_event(dose_name, led_object):
    current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print(f"\n[{current_time}] It's time for the {dose_name} medicine!")
    
    speech_text = f"Please take your {dose_name} medicine."

    try:
        open_lid()
        
        tts_controller = TTSController(text=speech_text)
        tts_controller.start_speaking()
        
        led_stop_event = threading.Event()
        led_thread = threading.Thread(target=blink_led_non_blocking, args=(led_object, led_stop_event))
        led_thread.start()
        
        # Instantiate the GestureRecognition object here, for a clean run
        gesture_recognizer = cam.GestureRecognition(picam2_instance=picam2, reminder_time=REMINDER_DURATION_SECONDS)
        gesture_recognizer.initialize_models()
        
        print(f"Waiting for patient to take their {dose_name} medicine...")
        
        # Run the gesture recognition in the current thread
        medicine_was_taken = gesture_recognizer.gesture_recognition()
        
        # Stop all threads and clean up
        led_stop_event.set()
        led_thread.join()
        
        tts_controller.stop_speaking()

        if medicine_was_taken:
            message = f"Patient successfully took their {dose_name} medicine."
            log_medication_event(dose_name, "taken", message)
        else:
            message = f"Patient missed their {dose_name} medicine dose."
            log_medication_event(dose_name, "missed", message)

    except Exception as e:
        print(f"An unexpected error occurred during {dose_name} medicine event: {e}")
        log_medication_event(dose_name, "error", f"Error during {dose_name} event: {e}")
    finally:
        close_lid()

def load_and_schedule_medications():
    print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Fetching and reloading medication schedule from Firestore...")
    doc_ref = db.collection('medication_schedules').document('user_schedule')
    try:
        doc = doc_ref.get()
        if doc.exists:
            firestore_schedule = doc.to_dict()
            print("Schedule fetched successfully from Firestore:")
            print(firestore_schedule)

            all_jobs = schedule.get_jobs()
            for job in all_jobs:
                if job != job_instance:
                    schedule.cancel_job(job)

            print("Existing schedules cleared.")

            for dose_name, details in firestore_schedule.items():
                if dose_name in LED_PINS and "time" in details:
                    time_str = details["time"]
                    led_object = LED_PINS[dose_name]
                    schedule.every().day.at(time_str).do(medicine_time_event, dose_name, led_object)
                    print(f"Scheduled {dose_name} medicine for {time_str} daily, using LED on GPIO {led_object.pin}.")
                else:
                    print(f"Warning: Missing time or invalid dose name '{dose_name}' in Firestore schedule for {dose_name}.")
            print("Medication schedules loaded and set from Firestore.")
        else:
            print("No 'user_schedule' document found in 'medication_schedules' collection. Please create it in Firestore.")
            print("No schedules will be set from Firestore for this session.")
    except Exception as e:
        print(f"Error loading schedule from Firestore: {e}")
        print("Falling back to no schedule or previously loaded schedule if any.")

print("\nMedicine Dispenser System Started.")

load_and_schedule_medications()
job_instance = schedule.every(10).seconds.do(load_and_schedule_medications)
print("Scheduled automatic re-loading of medication schedules every 10 seconds.")

print(f"Reminder duration (lid open & LED blinking) set to {REMINDER_DURATION_SECONDS} seconds.")
print("Press Ctrl+C to exit.")

try:
    while True:
        schedule.run_pending()
        time.sleep(1)
except KeyboardInterrupt:
    print("\nExiting Medicine Dispenser System due to KeyboardInterrupt.")
finally:
    print("Cleaning up hardware resources...")
    servo.close()
    for led in LED_PINS.values():
        led.close()
    print("Resources cleaned up. Goodbye!")