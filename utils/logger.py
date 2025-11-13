from datetime import datetime
from pathlib import Path

class Logger:
    def __init__(self, output_file: str = None):
        self.output_file = output_file
        if output_file:
            Path(self.output_file).parent.mkdir(parents=True, exist_ok=True)

            with open(self.output_file, 'w', encoding='utf-8') as f:
                f.write(f"--- Log started at {datetime.now()} ---\n")

    def _log_to_file(self, message: str):
        if self.output_file:
            with open(self.output_file, 'a', encoding='utf-8') as f:
                f.write(message + "\n")

    def info(self, message: str, doPrint = True):
        message = f"{datetime.now().strftime('%Y%m%d_%H%M%S')} [INFO] {message}"
        if(doPrint):
            print(message)
        self._log_to_file(message)

    def warning(self, message: str, doPrint = True):
        message = f"{datetime.now().strftime('%Y%m%d_%H%M%S')} [WARNING] {message}"
        if(doPrint):
            print(message)
        self._log_to_file(message)

    def error(self, message: str, doPrint = True):
        message = f"{datetime.now().strftime('%Y%m%d_%H%M%S')} [ERROR] {message}"
        if(doPrint):
            print(message)
        self._log_to_file(message)

default_logger = Logger(f"logs/logger_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")