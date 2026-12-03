"""One error type. Each error has a code and a plain message."""


class CseError(Exception):
    def __init__(self, code, message, exit_code=2):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.exit_code = exit_code
