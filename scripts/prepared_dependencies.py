"""Complete grammar for a deliberately bounded standalone text collection.

This is not a general Markdown parser. Unknown syntax, external references,
unresolved targets and changes in reference resolution are refused. Paths
remain portable ASCII; document prose may be Unicode. No reference rewriting.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import PurePosixPath

from docrefactor.generated_recovery_record import digest

PROFILE = "standalone-utf8-markdown-prefix-v1"
EXTENSIONS = frozenset({".txt", ".md", ".markdown"})
TEXT_LIMIT = 1024 * 1024
MAX_LINKS = 128
MAX_COLLECTION_LINKS = 512
PUNCTUATION = frozenset(" \t\r\n.,;!?'¿¡’‘“”")
LINK = re.compile(r"\[([^\[\]\r\n]{1,512})\]\(([A-Za-z0-9._/-]{1,512})\)")
HEADING = re.compile(r"#{1,6} ")


def require(ok: bool, code: str) -> None:
    if not ok:
        raise RuntimeError("prepared_move_" + code)


def prose(text: str) -> None:
    require(all(char in PUNCTUATION or unicodedata.category(char)[0] in "LMN"
                for char in text)
            and re.search(r"\.[^ \t\r\n]", text) is None,
            "unsupported_dependency_syntax")


def references(path: str, raw: bytes) -> list[str]:
    require(len(raw) <= TEXT_LIMIT, "unsupported_dependency_syntax")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeError:
        raise RuntimeError("prepared_move_unsupported_dependency_syntax") from None
    suffix = PurePosixPath(path).suffix
    require(suffix in EXTENSIONS, "unsupported_dependency_format")
    if suffix == ".txt":
        prose(text)
        return []
    # Only unindented paragraphs, headings and single-level bullet lines,
    # with inline relative links. No images, code, HTML, reference-style
    # links, escapes, entities, emphasis, front matter or nested markup.
    require("\t" not in text and "\r" not in text.replace("\r\n", ""),
            "unsupported_dependency_syntax")
    result = []
    for line in text.split("\n"):
        line = line.removesuffix("\r")
        if not line:
            continue
        require(not line.startswith(" "), "unsupported_dependency_syntax")
        heading = HEADING.match(line)
        if heading:
            line = line[heading.end():]
        elif line.startswith("- "):
            line = line[2:]
        require(bool(line) and not line.startswith(" "), "unsupported_dependency_syntax")
        start = 0
        for match in LINK.finditer(line):
            before = line[start:match.start()]
            require(not before.endswith("!") and len(result) < MAX_LINKS,
                    "unsupported_dependency_syntax")
            prose(before)
            prose(match.group(1))
            require(bool(match.group(1).strip()), "unsupported_dependency_syntax")
            result.append(match.group(2))
            start = match.end()
        prose(line[start:])
    return result


def resolve(owner: str, target: str, directories: set[str]) -> str:
    require(not target.startswith("/") and not target.endswith("/"),
            "unsupported_dependency_syntax")
    parts = list(PurePosixPath(owner).parent.parts)
    components = target.split("/")
    for part in components:
        require(bool(part), "unsupported_dependency_syntax")
        require(("/".join(parts) or ".") in directories, "dependency_unresolved")
        if part == ".":
            continue
        if part == "..":
            require(bool(parts), "dependency_outside_scope")
            parts.pop()
        else:
            require(not part.startswith(".") and not part.endswith("."),
                    "unsupported_dependency_syntax")
            parts.append(part)
    require(bool(parts) and components[-1] not in {".", ".."}, "dependency_unresolved")
    return "/".join(parts)


def preservation(files: dict[str, list[str]], moves: list[list[str]],
                 directories: set[str]) -> str:
    """Bind all links to original document identity at every ordered prefix.

    The caller has already checked the complete inventory, immutable bytes,
    portable target names and noncolliding independent operations.
    """
    require(sum(len(links) for links in files.values()) <= MAX_COLLECTION_LINKS,
            "dependency_limit")
    edges = []
    for owner, links in sorted(files.items()):
        for target in links:
            original = resolve(owner, target, directories)
            require(original in files, "dependency_unresolved")
            edges.append([owner, target, original])
    for prefix in range(len(moves) + 1):
        projected = dict(moves[:prefix])
        for owner, target, original in edges:
            require(resolve(projected.get(owner, owner), target, directories) == projected.get(original, original),
                    "dependency_resolution_changed")
    return digest({"profile": PROFILE, "documents": sorted(files), "edges": edges,
                   "moves": moves, "directories": sorted(directories)})
