import json
import re
import os
from typing import List
from datetime import datetime
from model.data import DataInstance
import google.generativeai as genai

from utils.logger import default_logger

def _detect_file_paths(text: str) -> List[str]:
    """
    Detect file paths in the input text using regex patterns.
    Returns a list of detected file paths.
    """
    # Pattern to match common file paths (relative and absolute)
    # Matches paths like: /path/to/file.txt, ./file.txt, ../file.txt, file.txt, C:\path\file.txt
    file_path_patterns = [
        r'(?:^|\s)([./~]?[^\s]+\.(?:txt|csv|json|xml|dat|log|py|java|js|ts|yaml|yml|md))\b',
        r'(?:^|\s)([A-Za-z]:\\[^\s]+\.(?:txt|csv|json|xml|dat|log|py|java|js|ts|yaml|yml|md))\b',
        r'(?:^|\s)(/?(?:[^\s/]+/)*[^\s/]+\.(?:txt|csv|json|xml|dat|log|py|java|js|ts|yaml|yml|md))\b'
    ]

    detected_paths = []
    for pattern in file_path_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        detected_paths.extend(matches)

    # Remove duplicates and filter valid paths
    unique_paths = list(set(detected_paths))
    valid_paths = []

    for path in unique_paths:
        path = path.strip()
        if path and os.path.exists(path):
            valid_paths.append(path)

    return valid_paths

def _read_file_content(file_path: str) -> str:
    """
    Read the content of a text file and return it as a string.
    Returns an error message if the file cannot be read.
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            content = file.read()
            return f"--- Content of file '{file_path}' ---\n{content}\n--- End of file '{file_path}' ---\n"
    except Exception as e:
        return f"--- Error reading file '{file_path}': {str(e)} ---\n"

def prompt_ai_for_data(prompt: str, model_name: str) -> List[DataInstance]:
    detected_files = _detect_file_paths(prompt)

    enhanced_prompt = prompt + "\n\n"

    if detected_files:
        enhanced_prompt += "=== DETECTED FILES ===\n"
        for file_path in detected_files:
            file_content = _read_file_content(file_path)
            enhanced_prompt += file_content + "\n"

    # Step 3: Create system prompt for Gemini
    system_prompt = """You are an expert in Vehicle Routing Problems (VRP) and data structuring.
Your task is to analyze the provided text and extract all VRP-related information, structuring it as a JSON array of data objects.

Each data object should have:
- "type": string - The category of data ("service", "vehicle", "depot", "customer", "location", "constraint", or other VRP-related type)
- "info": object - All relevant information about this data item, structured as key-value pairs

Guidelines:
1. SERVICES/CUSTOMERS: Include location coordinates, demands, time windows, service times, addresses, names, etc.
2. VEHICLES: Include capacity, start/end locations, costs, availability, vehicle types, etc.
3. DEPOTS: Include location coordinates, operating hours, capacity limits, etc.
4. CONSTRAINTS: Include distance limits, time limits, capacity constraints, etc.
5. LOCATIONS: Include coordinates, addresses, zone information, etc.

For location data, try to extract:
- Coordinates (latitude/longitude or x/y)
- Address information
- Zone or region information
- Any spatial constraints

For each item, preserve all original information and structure it logically in the "info" field.
If file contents are provided, clearly indicate which file each piece of data came from.

Output ONLY a valid JSON array of objects. Do not include explanations or markdown."""

    model = genai.GenerativeModel(model_name)
    full_prompt = f"{system_prompt}\n\nUser Input:\n{enhanced_prompt}"

    default_logger.info(f"Importer: Sending prompt to Gemini...")
    default_logger.info(f"Importer: Prompt:\n{full_prompt}", False)

    gen_start = datetime.now()
    response = None
    error = None
    try:
        response = model.generate_content(full_prompt)
    except Exception as e:
        error = e
    gen_end = datetime.now()
    response_time_ms = (gen_end - gen_start).total_seconds() * 1000

    if error is not None:
        default_logger.error(f"Importer: Error during Gemini API call in {response_time_ms} ms: {str(error)}")
        return []

    default_logger.info(f"Importer: Received response from Gemini in {response_time_ms} ms")
    default_logger.info(f"Importer: Response:\n{response.text}", False)

    # Step 5: Parse response
    response_text = response.text.strip()

    # Remove potential markdown code blocks
    if response_text.startswith('```json'):
        response_text = response_text[7:]
    if response_text.endswith('```'):
        response_text = response_text[:-3]
    response_text = response_text.strip()

    # Parse JSON response
    try:
        data_list = json.loads(response_text)
    except json.JSONDecodeError as e:
        default_logger.error(f"Importer: Error parsing JSON response: {str(e)}")
        return []

    # Step 6: Convert to DataInstance objects
    imported_data = []
    for item in data_list:
        if isinstance(item, dict) and 'type' in item and 'info' in item:
            imported_data.append(DataInstance(
                type=item['type'],
                info=item['info']
            ))

    return imported_data


def prompt_import_data(model_name: str) -> List[DataInstance]:
    print("Type your data import prompt.")
    print("Enter multiple lines for the prompt. To finish, enter a blank line.")
    lines = []
    while True:
        line = input()
        if line == "":
            break
        lines.append(line)
    user_prompt = "\n".join(lines)

    # Use the new prompt_ai_for_data function
    return prompt_ai_for_data(user_prompt, model_name)