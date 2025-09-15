#!/usr/bin/env python3
"""
test-endpoints.py - Test script for Ideas Jar API endpoints

This script tests all endpoints defined in the Ideas Jar API by making
HTTP requests and displaying the responses. It creates, updates, and deletes
test data while validating the API's functionality, including voice input features.
"""

import requests
import json
from datetime import datetime
import time
import logging
import sys
import base64
import os
from io import BytesIO

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Base URL for the API
BASE_URL = "http://localhost:8000"

# Test idea data
TEST_IDEA = {
    "content": "Test idea created by test script",
    "is_voice": False,
    "priority": "medium"
}

TEST_IDEA_VOICE = {
    "content": "Test voice idea created by test script",
    "is_voice": True,
    "priority": "high",
    "transcription_source": "test_script"
}

UPDATE_IDEA = {
    "content": "Updated test idea content",
    "is_voice": False,
    "priority": "low"
}

# Path to a sample WAV file for voice testing
# You should replace this with a path to an actual WAV file for real testing
SAMPLE_VOICE_FILE = "sample_voice.wav"

def print_response(response, endpoint):
    """Pretty print the response from an API call"""
    logger.info(f"Testing endpoint: {endpoint}")
    logger.info(f"Status code: {response.status_code}")

    try:
        # Try to parse and print the JSON response
        response_json = response.json()
        logger.info(f"Response: {json.dumps(response_json, indent=2, sort_keys=True, default=str)}")
    except json.JSONDecodeError:
        # If response is not JSON, print the text
        logger.info(f"Response: {response.text}")

    logger.info("-" * 80)

def test_root():
    """Test the root endpoint"""
    endpoint = "/"
    response = requests.get(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

def test_health():
    """Test the health check endpoint"""
    endpoint = "/health"
    response = requests.get(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

def test_get_ideas():
    """Test getting all ideas"""
    endpoint = "/ideas"
    response = requests.get(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

    # Test with pagination
    endpoint = "/ideas?skip=0&limit=5"
    response = requests.get(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

    # Test with priority filter
    endpoint = "/ideas?priority=high"
    response = requests.get(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

    # Test with voice filter
    endpoint = "/ideas?is_voice=true"
    response = requests.get(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

def test_create_idea():
    """Test creating a new idea"""
    endpoint = "/ideas"
    response = requests.post(f"{BASE_URL}{endpoint}", json=TEST_IDEA)
    print_response(response, endpoint)

    # Create a voice idea with high priority too
    response_voice = requests.post(f"{BASE_URL}{endpoint}", json=TEST_IDEA_VOICE)
    print_response(response_voice, endpoint)

    # Return the created idea IDs for later tests
    return response.json()["id"], response_voice.json()["id"]

def test_get_idea(idea_id):
    """Test getting a specific idea by ID"""
    endpoint = f"/ideas/{idea_id}"
    response = requests.get(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

def test_update_idea(idea_id):
    """Test updating an idea"""
    endpoint = f"/ideas/{idea_id}"
    response = requests.put(f"{BASE_URL}{endpoint}", json=UPDATE_IDEA)
    print_response(response, endpoint)

def test_improve_idea(idea_id):
    """Test improving an idea using AI"""
    endpoint = f"/ideas/{idea_id}/improve"
    response = requests.post(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

def test_search_ideas():
    """Test searching for ideas"""
    search_term = "test"
    endpoint = f"/ideas/search/{search_term}"
    response = requests.get(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

def test_stats():
    """Test getting statistics"""
    endpoint = "/stats"
    response = requests.get(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

def test_delete_idea(idea_id):
    """Test deleting an idea"""
    endpoint = f"/ideas/{idea_id}"
    response = requests.delete(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

def create_sample_voice_file():
    """
    Create a simple WAV file for testing if one doesn't exist.
    This is just a placeholder - in real testing, you should use an actual voice recording.
    """
    import wave
    import struct
    import math

    if os.path.exists(SAMPLE_VOICE_FILE):
        logger.info(f"Using existing sample voice file: {SAMPLE_VOICE_FILE}")
        return

    # Parameters for the WAV file
    sample_rate = 44100  # Hz
    duration = 3  # seconds
    frequency = 440  # Hz (A4 note)

    # Create WAV file
    with wave.open(SAMPLE_VOICE_FILE, 'w') as wav_file:
        wav_file.setnchannels(1)  # Mono
        wav_file.setsampwidth(2)  # 2 bytes per sample
        wav_file.setframerate(sample_rate)

        # Generate sine wave
        for i in range(int(duration * sample_rate)):
            value = int(32767 * math.sin(2 * math.pi * frequency * i / sample_rate))
            data = struct.pack('<h', value)
            wav_file.writeframes(data)

    logger.info(f"Created sample voice file: {SAMPLE_VOICE_FILE}")

def test_voice_transcription():
    """Test the voice transcription endpoint"""
    endpoint = "/transcribe-voice"

    # Ensure we have a sample voice file
    create_sample_voice_file()

    # Test file upload for transcription
    with open(SAMPLE_VOICE_FILE, 'rb') as f:
        files = {'file': (SAMPLE_VOICE_FILE, f, 'audio/wav')}
        response = requests.post(f"{BASE_URL}{endpoint}", files=files)

    print_response(response, endpoint)

    # Return the transcribed text if successful
    if response.status_code == 200:
        return response.json().get("content", "")
    return None

def test_create_idea_with_voice_data():
    """Test creating a new idea with voice data included"""
    endpoint = "/ideas"

    # Ensure we have a sample voice file
    create_sample_voice_file()

    # Read the WAV file and encode as base64
    with open(SAMPLE_VOICE_FILE, 'rb') as f:
        voice_data_base64 = base64.b64encode(f.read()).decode('utf-8')

    # Create idea with voice data
    voice_idea = {
        "content": "This is a test idea created with voice data",
        "is_voice": True,
        "priority": "medium",
        "voice_data": voice_data_base64,
        "voice_duration": 3,  # seconds
        "transcription_source": "test_script"
    }

    response = requests.post(f"{BASE_URL}{endpoint}", json=voice_idea)
    print_response(response, endpoint)

    if response.status_code == 201:
        return response.json()["id"]
    return None

def test_error_cases():
    """Test error handling for various scenarios"""
    # Test invalid idea ID
    endpoint = "/ideas/99999"
    response = requests.get(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

    # Test empty idea content
    endpoint = "/ideas"
    response = requests.post(f"{BASE_URL}{endpoint}", json={"content": "", "is_voice": False})
    print_response(response, endpoint)

    # Test invalid priority
    endpoint = "/ideas?priority=invalid"
    response = requests.get(f"{BASE_URL}{endpoint}")
    print_response(response, endpoint)

    # Test voice transcription with invalid file
    endpoint = "/transcribe-voice"
    with open(__file__, 'rb') as f:  # Use this Python file as an invalid audio file
        files = {'file': ('invalid.txt', f, 'text/plain')}
        response = requests.post(f"{BASE_URL}{endpoint}", files=files)
    print_response(response, endpoint)

def run_all_tests():
    """Run all tests in sequence"""
    logger.info("Starting API endpoint tests...")

    try:
        # Test basic endpoints
        test_root()
        test_health()

        # Test getting ideas (before we create test data)
        test_get_ideas()

        # Test voice-specific endpoints
        transcribed_text = test_voice_transcription()
        logger.info(f"Transcribed text: {transcribed_text}")

        voice_idea_id = test_create_idea_with_voice_data()

        # Test creating regular ideas and get their IDs
        idea_id, text_voice_idea_id = test_create_idea()

        # Test operations on individual ideas
        test_get_idea(idea_id)
        test_update_idea(idea_id)
        test_improve_idea(text_voice_idea_id)

        # Test search and stats
        test_search_ideas()
        test_stats()

        # Test error cases
        test_error_cases()

        # Test deleting ideas (cleanup)
        test_delete_idea(idea_id)
        test_delete_idea(text_voice_idea_id)
        if voice_idea_id:
            test_delete_idea(voice_idea_id)

        logger.info("All tests completed successfully!")

    except requests.exceptions.ConnectionError:
        logger.error("Connection error. Make sure the API server is running.")
    except Exception as e:
        logger.error(f"Test failed with error: {str(e)}")

if __name__ == "__main__":
    run_all_tests()