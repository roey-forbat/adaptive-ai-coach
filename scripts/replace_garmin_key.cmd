@echo off
rem Replace the Garmin key here and in the cloud. The key is typed at a hidden prompt.
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m coach.integrations.garmin.set_key --cloud
pause
