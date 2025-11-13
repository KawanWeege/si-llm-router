import json
from datetime import datetime
import google.generativeai as genai
from model.data import DataInstance
from utils.logger import default_logger

def prompt_ai_for_data(user_prompt: str, data: list[DataInstance], model_name: str) -> None:
    # Convert DataInstance objects to serializable format for the prompt
    data_for_prompt = []
    for item in data:
        data_for_prompt.append({
            "type": item.type,
            "info": item.info
        })

    data_json = json.dumps(data_for_prompt, indent=2)

    # Create comprehensive system prompt for Gemini
    system_prompt = f"""You are a Python expert specializing in data analysis and report generation for Vehicle Routing Problems (VRP).

Your task is to generate Python code that will analyze the provided VRP data and create a report based on the user's request.

AVAILABLE DATA:
The variable 'data' contains a list of dictionaries with the following structure:
{data_json}

USER REQUEST:
{user_prompt}

INSTRUCTIONS:
1. Generate Python code that processes the 'data' variable to fulfill the user's request
2. For visualizations, use matplotlib (import matplotlib.pyplot as plt)
3. For complex reports, you can use libraries like pandas for data manipulation
5. Include data analysis, statistics, or summaries as requested
7. Make the code self-contained and executable. Do not use if __name__ == "__main__", because the code will be run directly.
8. Handle edge cases and empty data gracefully
10. PLEASE DO NOT ADD EXAMPLE DATA IN THE OUTPUT CODE. ONLY USE THE 'data' VARIABLE PROVIDED.
11. NO EXAMPLES!!!!!!

AVAILABLE LIBRARIES:
- matplotlib.pyplot (for graphs and plots)
- pandas (for data manipulation)
- numpy (for numerical operations)
- json (already imported)
- Standard Python libraries (statistics, collections, etc.)

The data variable is already available in the execution environment.

Output ONLY the Python code, no explanations or markdown. The code should be ready to execute."""

    # Initialize Gemini model
    model = genai.GenerativeModel(model_name)
    default_logger.info(f"Reporter: Sending report generation prompt to Gemini...")
    default_logger.info(f"Reporter: Report Generation Prompt:\n{system_prompt}", False)

    # Send request to Gemini
    gen_start = datetime.now()
    response = None
    error = None
    try:
        response = model.generate_content(system_prompt)
    except Exception as e:
        error = e
    gen_end = datetime.now()
    response_time_ms = (gen_end - gen_start).total_seconds() * 1000

    if error is not None:
        default_logger.error(f"Reporter: Error during Gemini API call in {response_time_ms} ms: {str(error)}")
        return

    default_logger.info(f"Reporter: Received response from Gemini in {response_time_ms} ms")
    default_logger.info(f"Reporter: Response:\n{response.text}", False)

    # Extract the generated code
    code = response.text.strip()

    # Remove potential markdown code blocks
    if code.startswith('```python'):
        code = code[9:]
    elif code.startswith('```'):
        code = code[3:]
    if code.endswith('```'):
        code = code[:-3]
    code = code.strip()

    # Prepare execution environment
    exec_globals = {
        '__builtins__': __builtins__,
        'data': data_for_prompt,
        'json': json,
    }

    # Try to import common libraries
    try:
        import matplotlib.pyplot as plt
        exec_globals['plt'] = plt
        exec_globals['matplotlib'] = __import__('matplotlib')
    except ImportError:
        print("Warning: matplotlib not available. Install with: pip install matplotlib")

    try:
        import pandas as pd
        exec_globals['pd'] = pd
        exec_globals['pandas'] = pd
    except ImportError:
        print("Warning: pandas not available. Install with: pip install pandas")

    try:
        import numpy as np
        exec_globals['np'] = np
        exec_globals['numpy'] = np
    except ImportError:
        print("Warning: numpy not available. Install with: pip install numpy")

    # Add standard libraries
    exec_globals.update({
        'statistics': __import__('statistics'),
        'collections': __import__('collections'),
        'math': __import__('math'),
        'datetime': __import__('datetime'),
    })

    # Execute the generated code
    exec_start = datetime.now()
    try:
        exec(code, exec_globals)
    except Exception as e:
        default_logger.error(f"Reporter: Error executing generated code: {e}")
    exec_end = datetime.now()
    exec_time_ms = (exec_end - exec_start).total_seconds() * 1000
    default_logger.info(f"Reporter: Executed generated code in {exec_time_ms} ms")


def prompt_generate_report(data: list[DataInstance], model_name: str) -> None:
    print("Type your report generation prompt.")
    print("Enter multiple lines for the prompt. To finish, enter a blank line.")
    lines = []
    while True:
        line = input()
        if line == "":
            break
        lines.append(line)
    user_prompt = "\n".join(lines)

    # Use the new prompt_ai_for_data function
    prompt_ai_for_data(user_prompt, data, model_name)