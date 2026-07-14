import speech_recognition as sr
import threading
import time

recognizer = sr.Recognizer()

# Countdown timer function
def countdown(seconds):
    for i in range(seconds, 0, -1):
        print(f"\rListening... {i:2d} seconds remaining", end="")
        time.sleep(1)
    print("\rListening finished!                ")

input("Press Enter to start recording for 15 seconds...")

with sr.Microphone() as source:
    print("Adjusting for ambient noise...")
    recognizer.adjust_for_ambient_noise(source, duration=1)

    # Start countdown in a separate thread
    timer_thread = threading.Thread(target=countdown, args=(15,))
    timer_thread.start()

    # Record audio for 15 seconds
    audio = recognizer.record(source, duration=15)

    # Wait for timer to finish
    timer_thread.join()

print("\nProcessing speech...\n")

try:
    text = recognizer.recognize_google(audio)

    print("Recognized Text:")
    print("-" * 50)
    print(text)
    print("-" * 50)

except sr.UnknownValueError:
    print("Sorry, I couldn't understand the speech.")

except sr.RequestError as e:
    print("Could not connect to Google's Speech Recognition service.")
    print(e)