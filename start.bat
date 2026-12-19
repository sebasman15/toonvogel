@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
.venv\Scripts\python -c "import pygame, sounddevice, numpy" >nul 2>&1 || .venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
if errorlevel 1 pause
