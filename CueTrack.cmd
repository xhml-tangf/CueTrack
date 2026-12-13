@echo off
rem SPDX-License-Identifier: AGPL-3.0-only
cd /d "%~dp0"
start "" "%~dp0.venv\Scripts\pythonw.exe" -X utf8 "%~dp0cuetrack_ui.py"
