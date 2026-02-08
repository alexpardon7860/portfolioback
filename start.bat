@echo off
echo Installing dependencies...
pip install -r requirements.txt

echo.
echo Starting backend server...
echo Backend will be available at: http://localhost:8000
echo API documentation at: http://localhost:8000/docs
echo.

uvicorn server:app --reload --host 0.0.0.0 --port 8000
