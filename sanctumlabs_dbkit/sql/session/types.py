"""Type variables used by session decorator and callable wrappers."""

from collections.abc import Callable
from typing import Any, TypeVar

FuncT = TypeVar("FuncT", bound=Callable[..., Any])
