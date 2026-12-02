"""Stable error codes usable without Qt in DSP and file boundaries."""


class AppError(ValueError):
    def __init__(self, code, detail=''):
        self.code = code
        self.detail = str(detail)
        super().__init__(self.detail or code)
