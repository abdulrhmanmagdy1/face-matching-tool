"""Error type raised by the matching engine."""


class FaceError(Exception):
    """A user-facing failure.

    code: "invalid_image" | "no_face" | "model_missing"
    index: 1 or 2 for the input image that failed, None for model errors.
    """

    def __init__(self, code, message, index=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.index = index
