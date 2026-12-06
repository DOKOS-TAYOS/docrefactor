"""A small full-match regular language with no backtracking or external engine.

The grammar permits fixed-width atoms and at most one quantified atom.
The fixed prefix/suffix uniquely determine the repeated substring.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

MAX_PATTERN = 256
MAX_PATH = 4096
Atom = frozenset[str] | None
ESCAPABLE = frozenset(".[]*+?(){}|^$-")
CLASS_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")
RANGES = ("abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "0123456789")


def accepts(atom: Atom, char: str) -> bool:
    return atom is None or char in atom


@dataclass(frozen=True)
class Pattern:
    prefix: tuple[Atom, ...]
    suffix: tuple[Atom, ...]
    repeated: Atom
    quantifier: str

    def fullmatch(self, value: str) -> bool:
        # A denial must not be bypassed by an unassessable path.
        if len(value) > MAX_PATH:
            return True
        middle = len(value) - len(self.prefix) - len(self.suffix)
        if middle < 0:
            return False
        if not self.quantifier and middle != 0:
            return False
        if self.quantifier == "+" and middle == 0:
            return False
        if self.quantifier == "?" and middle > 1:
            return False
        if not all(accepts(atom, char) for atom, char in zip(self.prefix, value)):
            return False
        end = len(value) - len(self.suffix)
        if not all(accepts(atom, char) for atom, char in zip(self.suffix, value[end:])):
            return False
        return all(accepts(self.repeated, value[index])
                   for index in range(len(self.prefix), end))


def character_class(pattern: str, index: int) -> tuple[frozenset[str], int]:
    end = pattern.find("]", index)
    if end == -1 or end == index:
        raise ValueError("invalid bounded regex class")
    members: set[str] = set()
    while index < end:
        first = pattern[index]
        if first not in CLASS_CHARS:
            raise ValueError("unsupported bounded regex class")
        if index + 1 < end and pattern[index + 1] == "-":
            if index + 2 >= end:
                raise ValueError("invalid bounded regex range")
            last = pattern[index + 2]
            if not any(first in alphabet and last in alphabet for alphabet in RANGES) or first > last:
                raise ValueError("invalid bounded regex range")
            members.update(chr(code) for code in range(ord(first), ord(last) + 1))
            index += 3
        else:
            members.add(first)
            index += 1
    return frozenset(members), end + 1


@lru_cache(maxsize=256)
def compile_pattern(pattern: str) -> Pattern:
    if (not 1 <= len(pattern) <= MAX_PATTERN or not pattern.isascii()
            or any(ord(char) < 32 or ord(char) == 127 for char in pattern)):
        raise ValueError("invalid bounded regex pattern")
    prefix: list[Atom] = []
    suffix: list[Atom] = []
    repeated: Atom = None
    quantifier = ""
    index = 0
    while index < len(pattern):
        char = pattern[index]
        index += 1
        if char == ".":
            atom: Atom = None
        elif char == "[":
            atom, index = character_class(pattern, index)
        elif char == "\\":
            if index == len(pattern) or pattern[index] not in ESCAPABLE:
                raise ValueError("unsupported bounded regex escape")
            atom = frozenset(pattern[index])
            index += 1
        elif char in "](){}|^$*+?":
            raise ValueError("unsupported bounded regex operator")
        else:
            atom = frozenset(char)
        if index < len(pattern) and pattern[index] in "*+?":
            if quantifier:
                raise ValueError("only one variable quantifier is supported")
            quantifier = pattern[index]
            repeated = atom
            index += 1
        else:
            (suffix if quantifier else prefix).append(atom)
    return Pattern(tuple(prefix), tuple(suffix), repeated, quantifier)
