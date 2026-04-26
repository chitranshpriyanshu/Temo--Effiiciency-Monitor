@echo off
pyinstaller --onefile --name StressDetectorAdmin --add-data "templates;templates" --add-data "static;static" admin_main.py
