"""Type variables used by session decorator and callable wrappers."""

from typing import Any, Callable, TypeVar

FuncT = TypeVar("FuncT", bound=Callable[..., Any])
