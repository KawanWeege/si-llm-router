import json
from datetime import datetime
import google.generativeai as genai
from model.data import DataInstance
from utils.logger import default_logger
import traceback
import sys

MAX_ITERATIONS = 100

class ExecutionError:
    def __init__(self, code: str, error: Exception, traceback: str):
        self.code = code
        self.error = error
        self.traceback = traceback


def _create_generate_code_prompt(data_instances: list[DataInstance], user_prompt: str) -> str:
    data_examples = {data_instance.type: json.dumps({"type": data_instance.type, "info": data_instance.info}) for data_instance in data_instances}
    examples_str = '\n'.join([f"Type: {t} - DataInstance: {example}" for t, example in data_examples.items()])

    available_libraries = ['ortools', 'networkx', 'geopy', 'numpy', 'scipy']
    # Detect library versions
    library_versions = {}
    for lib in available_libraries:
        try:
            module = __import__(lib)
            version = getattr(module, '__version__', 'unknown')
            library_versions[lib] = version
        except ImportError:
            library_versions[lib] = 'not installed'
    available_libraries = [f"{lib} (version {version})" for lib, version in library_versions.items() if version != 'not installed']

    return f"""You are an expert in Vehicle Routing Problems (VRP) and optimization algorithms.

USER REQUIREMENTS:
{user_prompt}

Your objective is to write a Python script that will receive a 'data' variable which is a list of DataInstance objects containing all necessary information about services, vehicles, and depots.
This variable is already defined and populated when your code is executed.
The DataInstance has the following structure:
- type: string indicating the type of data (e.g., 'service', 'vehicle', 'depot')
- info: dictionary containing relevant attributes for that data type

The following types of DataInstance objects will be available, grouped by type, with one example each, inside the data variable:
{examples_str}

REQUIREMENTS:
1. Your solution must return a list called 'solution_routes' containing DataInstance objects
2. Each DataInstance should have a 'type' (string) and 'info' (dictionary) attribute
3. Statistics must be embedded into the route DataInstances
4. Create a standalone DataInstance for global solution statistics
5. Use your expertise to determine the best structure and content for the solution
6. IMPORTANT: DO NOT ADD EXAMPLE DATA OR MOCK DATA IN THE OUTPUT CODE. ONLY USE THE 'data' VARIABLE PROVIDED.
7. Make the code self-contained and executable. Do not use if __name__ == "__main__", because the code will be run directly.

AVAILABLE LIBRARIES:
The code will be executed using Python version {sys.version.split()[0]}.
You can import and use any standard libraries plus: {', '.join(available_libraries)}
Include error handling for missing libraries.

Note: when using ortools, take note of the following:
- The enums for the solver status codes ROUTING_NOT_SOLVED, ROUTING_SUCCESS, ROUTING_FAIL, ROUTING_FAIL_TIMEOUT, ROUTING_INVALID are not available anywhere. You must use their integer values directly:
-- 0: 'ROUTING_NOT_SOLVED'
-- 1: 'ROUTING_SUCCESS'
-- 2: 'ROUTING_FAIL'
-- 3: 'ROUTING_FAIL_TIMEOUT'
-- 4: 'ROUTING_INVALID'
- When setting matrices for RegisterTransitCallback, such as distance or time matrices, ortools expects integer values. Make sure that, when converting from float to int, consider a precision of 4 decimal places (i.e., multiply float values by 10,000 and convert to int). When generating statistics, convert back to float by dividing by 10,000.

Output ONLY executable Python code with no explanations or markdown. The code should define 'solution_routes' as a list of DataInstance objects."""

def _create_generate_code_failed_prompt(error: Exception) -> str:
    return f"""The previous attempt to generate the routing code failed with the following error:
{str(error)}"""

def _create_failed_execute_code_prompt(error: ExecutionError) -> str:
    error_reason = ""

    if error.code == 'execution_error':
        error_reason = f"The code has failed to execute with the following error:\n{str(error.error)}\nTraceback:\n{error.traceback}"
    if error.code == 'missing_solution_routes':
        error_reason = "The code did not define the required 'solution_routes' variable."
    if error.code == 'invalid_solution_routes':
        error_reason = "The 'solution_routes' variable is not a list."
    if error.code == 'conversion_error':
        error_reason = f"The 'solution_routes' variable could not be converted to DataInstance objects due to the following error:\n{str(error.error)}"

    return f"The previous attempt to execute the routing code failed with the following error:\n{error_reason}"

def _create_validation_prompt(user_prompt: str, input_data: list[DataInstance], generated_code: str, solution_routes: list[DataInstance]) -> str:
    input_data_str = json.dumps([{"type": item.type, "info": item.info} for item in input_data])
    solution_routes_str = json.dumps([{"type": item.type, "info": item.info} for item in solution_routes])

    return f"""You are an expert validator for Vehicle Routing Problems (VRP).

ORIGINAL USER REQUIREMENTS:
{user_prompt}

INPUT DATA:
{input_data_str}

GENERATED CODE:
{generated_code}

OUTPUT DATA:
{solution_routes_str}

VALIDATION TASK:
Carefully analyze the solution against the user requirements and input data.

CHECK THE FOLLOWING:
1. ✅ All services/customers are properly assigned to routes
2. ✅ Vehicle capacities are not exceeded
5. ✅ Route structures are logical and feasible
6. ✅ Statistics and metrics are accurate
7. ✅ All constraints from user requirements are satisfied
8. ✅ Solution appears optimal or near-optimal

RESPONSE FORMAT:
If the solution is acceptable, respond with: "APPROVED"

If the solution has issues, respond with: "REJECTED: [detailed explanation of why the solution is rejected, including specific problems, constraint violations, or areas for improvement]"

Your rejection reason should be specific and constructive to help improve the next iteration."""


def _create_validation_rejection_prompt(rejection_reason: str) -> str:
    return f"""The previous routing solution was rejected for the following reason:\n{rejection_reason}\nBased on this feedback, generate a new Python script to produce an improved routing solution that addresses the issues mentioned. Please only provide the complete Python code without any explanations."""

def _extract_code_from_response(response: str) -> str:
    code = response.text.strip()

    # Remove potential markdown code blocks
    if code.startswith('```python'):
        code = code[9:]
    elif code.startswith('```'):
        code = code[3:]
    if code.endswith('```'):
        code = code[:-3]
    code = code.strip()

    return code

def _collect_prompt_from_user() -> str:
    print("Type your routing request.")
    print("Enter multiple lines for the prompt. To finish, enter a blank line.")
    lines = []
    while True:
        line = input()
        if line.strip() == "":
            break
        lines.append(line)
    user_prompt = "\n".join(lines)
    default_logger.info(f"Router: User prompt collected:\n{user_prompt}", False)
    return user_prompt

def _send_generate_code_prompt(chat_session, prompt: str) -> str:
        default_logger.info("Router: Sending routing prompt to Gemini...")
        default_logger.info(f"Router: Routing prompt:\n{prompt}", False)

        response = None
        error = None
        start = datetime.now()
        try:
            response = chat_session.send_message(prompt)
        except Exception as e:
            error = e
        end = datetime.now()
        response_time_ms = (end - start).total_seconds() * 1000

        if error is not None:
            default_logger.error(f"Router: Error during Gemini request in {response_time_ms} ms:\n{error}")
            return "", error

        default_logger.info(f"Router: Response received from Gemini in {response_time_ms} ms")
        default_logger.info(f"Router: Gemini response:\n{response.text}", False)

        generated_code = _extract_code_from_response(response)

        return generated_code, None


def _execute_generated_code(code: str, data: list[DataInstance]) -> None:
    exec_globals = {
        '__builtins__': __builtins__,
        'data': data,
        'DataInstance': DataInstance,
        'json': json,
        'math': __import__('math'),
        'statistics': __import__('statistics'),
    }

    libraries_to_try = ['ortools', 'networkx', 'geopy', 'numpy', 'scipy']
    for lib_name in libraries_to_try:
        try:
            exec_globals[lib_name] = __import__(lib_name)
            if lib_name == 'numpy':
                exec_globals['np'] = exec_globals[lib_name]
        except ImportError:
            default_logger.warning(f"Router: {lib_name} not available. Install with: pip install {lib_name}")

    # Execute generated code
    default_logger.info("Router: Executing generated routing code...")
    default_logger.info("Router: Executing code:\n" + code, False)

    exec_error: ExecutionError = None
    exec_start = datetime.now()
    try:
        exec(code, exec_globals)
    except Exception as error:
        exec_error = ExecutionError(
            code='execution_error',
            error=error,
            traceback=traceback.format_exc()
        )
    exec_end = datetime.now()
    exec_time_ms = (exec_end - exec_start).total_seconds() * 1000
    default_logger.info(f"Router: Code executed in {exec_time_ms} ms")

    # Validate execution results
    if exec_error is not None:
        default_logger.error(f"Router: Error during code execution: {exec_error.error}")
        default_logger.error(f"Router: Traceback:\n{exec_error.traceback}")
        return [], exec_error

    if 'solution_routes' not in exec_globals:
        default_logger.error("Router: 'solution_routes' not defined in executed code.")
        return [], ExecutionError(
            code='missing_solution_routes',
            error=Exception("'solution_routes' not defined"),
            traceback=""
        )

    solution_routes_raw = exec_globals['solution_routes']
    if not isinstance(solution_routes_raw, list):
        default_logger.error("Router: 'solution_routes' is not a list.")
        return [], ExecutionError(
            code='invalid_solution_routes',
            error=Exception("'solution_routes' is not a list"),
            traceback=""
        )

    solution_routes = None
    try:
        solution_routes_tmp = []
        for item in solution_routes_raw:
            if isinstance(item, dict) and 'type' in item and 'info' in item:
                solution_routes_tmp.append(DataInstance(
                    type=item['type'],
                    info=item['info']
                ))
                continue

            if hasattr(item, 'type') and hasattr(item, 'info'):
                solution_routes_tmp.append(DataInstance(
                    type=item.type,
                    info=item.info
                ))
                continue

            raise Exception(f"Invalid item in solution_routes: {str(item)}")
        solution_routes = solution_routes_tmp
    except Exception as e:
        default_logger.error(f"Router: Error converting solution routes to DataInstance objects: {e}")
        return [], ExecutionError(
            code='conversion_error',
            error=e,
            traceback=""
        )

    default_logger.info(f"Router: Successfully obtained {len(solution_routes)} routed DataInstance objects.")
    return solution_routes, None


def _send_validate_results_prompt(model, prompt: str) -> bool:
    default_logger.info("Router: Sending validation prompt to Gemini...")
    default_logger.info(f"Router: Validation prompt:\n{prompt}", False)

    response = None
    start = datetime.now()
    try:
        response = model.generate_content(prompt)
    except Exception as e:
        default_logger.error(f"Router: Error during Gemini request for validation:\n{e}")
        return False, "", e
    end = datetime.now()
    response_time_ms = (end - start).total_seconds() * 1000

    default_logger.info(f"Router: Validation response received from Gemini in {response_time_ms} ms")
    default_logger.info(f"Router: Gemini validation response:\n{response.text}", False)

    response_text = response.text.strip()
    if response_text.startswith("APPROVED"):
        return True, "", None
    elif response_text.startswith("REJECTED:"):
        rejection_reason = response_text[len("REJECTED:"):].strip()
        return False, rejection_reason, None
    else:
        return False, "", Exception(f"Unexpected validation response format: {response_text}")


def _run_llm_routing(values: list[DataInstance], user_prompt: str, model_name: str) -> str:
    code_generator_model = genai.GenerativeModel(model_name)
    chat_session = code_generator_model.start_chat()

    validation_model = genai.GenerativeModel(model_name)

    generate_code_prompt = None
    for iteration in range(MAX_ITERATIONS):
        default_logger.info(f"Router: LLM routing iteration {iteration + 1}")

        # Generate initial prompt
        if generate_code_prompt is None:
            generate_code_prompt = _create_generate_code_prompt(values, user_prompt)

        # Generate code
        generated_code, error = _send_generate_code_prompt(chat_session, generate_code_prompt)
        if error is not None:
            generate_code_prompt = _create_generate_code_failed_prompt(error)
            continue

        # Execute code
        solution_routes, exec_error = _execute_generated_code(generated_code, values)
        if exec_error is not None:
            generate_code_prompt = _create_failed_execute_code_prompt(exec_error)
            continue

        # Validate
        validation_prompt = _create_validation_prompt(user_prompt, values, generated_code, solution_routes)
        is_approved, rejection_reason, error = _send_validate_results_prompt(validation_model, validation_prompt)
        if error is not None:
            continue

        if is_approved:
            default_logger.info("Router: Generated routing solution approved by Gemini.")
            return solution_routes

        generate_code_prompt = _create_validation_rejection_prompt(rejection_reason)
    return solution_routes



def prompt_llm_router(values: list[DataInstance], model_name: str) -> list[DataInstance]:
    user_prompt = _collect_prompt_from_user()
    routed_data = _run_llm_routing(values, user_prompt, model_name)
    return routed_data