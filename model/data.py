class DataInstance:
    def __init__(self, type: str, info: dict):
        self.type = type
        self.info = info

    def __str__(self):
        return f"DataInstance(type={self.type}, info={self.info})"

    def __getitem__(self, key):
        if key == "type":
            return self.type
        elif key == "info":
            return self.info
        else:
            raise KeyError(f"Key {key} not found in DataInstance")
