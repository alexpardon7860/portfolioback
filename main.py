"""
Main entry point for deployment platforms that expect main.py
This file imports the FastAPI app from server.py
"""
from server import app

__all__ = ['app']
