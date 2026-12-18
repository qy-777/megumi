from typing import Any

def locate(fn: Any, where: str = "", t: int | None = None) -> str:
    """Build a stable ``module.qualname`` locator for a callable / binding slot."""
    obj = getattr(fn, "__wrapped__", fn)
    module = getattr(obj, "__module__", None) or type(obj).__module__ or "?"
    qual = getattr(obj, "__qualname__", None) or type(obj).__qualname__ or "?"
    base = f"{module}.{qual}"
    if where:
        base += f"@{where}"
    if t is not None:
        base += f":t[{t}]"
    return base


class ContractViolation(ValueError):
    """A structured contract diagnostic; ``detail`` is JSON-serialisable."""

    def __init__(self, code: str, message: str, **context):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = dict(code=code, message=message, **context)


