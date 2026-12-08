"""Undo and redo for the Maps view: every move of a photo on the map is remembered, without a limit, until you leave the view (darktable's map undo, Ctrl+Z and Ctrl+Y)."""
from dataclasses import dataclass
from typing import Any


@dataclass
class Step:
    kind: str                 # "places" or "times": what the step changed
    label: str
    before: Any
    after: Any


class UndoStack:
    def __init__(self) -> None:
        self._done: list[Step] = []
        self._undone: list[Step] = []

    def push(self, step: Step) -> None:
        self._done.append(step)
        self._undone.clear()

    def can_undo(self) -> bool:
        return bool(self._done)

    def can_redo(self) -> bool:
        return bool(self._undone)

    def undo(self) -> Step | None:
        """The step to take back (the caller puts `before` back)."""
        if not self._done:
            return None
        step = self._done.pop()
        self._undone.append(step)
        return step

    def redo(self) -> Step | None:
        """The step to do again (the caller puts `after` back)."""
        if not self._undone:
            return None
        step = self._undone.pop()
        self._done.append(step)
        return step

    def clear(self) -> None:
        self._done.clear()
        self._undone.clear()

    def __len__(self) -> int:
        return len(self._done)
