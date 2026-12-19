"""Federation relation-edge parsing from Markdown body prose."""
from __future__ import annotations

import re

ID = re.compile(r'(?<![\w-])(?:[A-Z]+-[A-Za-z0-9_][A-Za-z0-9_-]*)(?:/[A-Z]+-[A-Za-z0-9_][A-Za-z0-9_-]*)*(?![\w-])')


def parse(body, prose):
    section = None
    verb = None
    edges = []
    declarations = set()
    for line in prose(body, keep_inline_code=True).splitlines():
        heading = re.match(r'^##\s+(.+?)\s*$', line)
        if heading:
            section = heading[1]; verb = None
        field = re.match(r'^\s*(?:[-*]\s+)?`?([a-z_]+)`?\s*:\s*(.*)$', line)
        if field:
            verb, value = field.groups()
            if section in ('关系','跨视角'):
                declarations.add(verb)
        elif verb and re.match(r'^\s+[-*]\s+',line):
            value = line
        else:
            if line.strip():
                verb = None
            continue
        if section not in ('关系','跨视角'):
            continue
        # IDs in link labels count, destinations do not create extra targets.
        value = re.sub(r'\[([^\]]*)\]\([^)]*\)',r'\1',value)
        for target in dict.fromkeys(ID.findall(value)):
            edges.append((verb,target,section))
    return edges, declarations
