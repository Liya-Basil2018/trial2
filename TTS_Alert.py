# tts_controller.py

import pyttsx3
import threading
import time

class TTSController:
    def __init__(self, text):
        self.text = text
        self.engine = pyttsx3.init()
        self.engine.setProperty('rate', 100)
        self.stop_event = threading.Event()
        self.thread = None

    def _speak_thread(self):
        """The core TTS loop to be run in a separate thread."""
        while not self.stop_event.is_set():
            try:
                # Say the text
                print(f"[TTS] Speaking: '{self.text}'")
                self.engine.say(self.text)
                self.engine.runAndWait()
                
                # Check the event again and wait before repeating
                if not self.stop_event.is_set():
                    time.sleep(5)  # Wait 5 seconds before repeating
            except Exception as e:
                print(f"[TTS] Error: {e}")
                self.stop_event.set() # Stop the loop on error
        
        self.engine.stop()
        print("[TTS] TTS thread stopped.")

    def start_speaking(self):
        """Starts the TTS in a new thread."""
        if not self.thread or not self.thread.is_alive():
            self.stop_event.clear()
            self.thread = threading.Thread(target=self._speak_thread)
            self.thread.start()

    def stop_speaking(self):
        """Signals the TTS thread to stop."""
        self.stop_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join()