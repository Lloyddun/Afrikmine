print("Python is working!")
import sys
print(f"Python version: {sys.version}")

try:
    from flask import Flask
    print("Flask imported successfully!")
except ImportError as e:
    print(f"Flask import error: {e}")

try:
    from flask_apscheduler import APScheduler
    print("Flask-APScheduler imported successfully!")
except ImportError as e:
    print(f"Flask-APScheduler import error: {e}")

print("Basic test completed.")
