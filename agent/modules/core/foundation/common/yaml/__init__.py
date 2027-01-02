"""Strict single-document YAML for Foundation consumers."""

__all__ = ["YamlError", "loads", "dumps"]


class YamlError(ValueError):
    def __init__(self, category, mark=None):
        self.category = category
        self.line = mark.line + 1 if mark else None
        self.column = mark.column + 1 if mark else None
        location = f" at {self.line}:{self.column}" if mark else ""
        super().__init__(category + location)


def _backend():
    import re

    try:
        import yaml
    except ImportError:
        raise YamlError("dependency: PyYAML>=6,<7 unavailable") from None
    version = getattr(yaml, "__version__", "unknown")
    if not re.fullmatch(r"6(?:[.][0-9]+)*(?:[.]post[0-9]+)?", str(version)):
        raise YamlError(f"dependency: PyYAML>=6,<7 required, found {version}")
    return yaml


def loads(source, *, string_keys=False):
    yaml = _backend()

    class Loader(yaml.SafeLoader):
        def compose_node(self, parent, index):
            # Merges, omap and pairs can consume containers without constructing them.
            node = super().compose_node(parent, index)
            if isinstance(node, yaml.MappingNode):
                allowed = ("tag:yaml.org,2002:map", "tag:yaml.org,2002:set")
            elif isinstance(node, yaml.SequenceNode):
                allowed = ("tag:yaml.org,2002:seq", "tag:yaml.org,2002:omap",
                           "tag:yaml.org,2002:pairs")
            else:
                return node
            if node.tag not in allowed:
                raise YamlError("parse", node.start_mark)
            return node

        def flatten_mapping(self, node):
            merged = False
            for key, source in node.value:
                if key.tag == "tag:yaml.org,2002:merge":
                    if merged:
                        raise YamlError("duplicate_key", key.start_mark)
                    merged = True
                    # Flattening skips constructors for special collections.
                    if isinstance(source, yaml.SequenceNode):
                        if source.tag != "tag:yaml.org,2002:seq":
                            raise YamlError("parse", source.start_mark)
                        sources = source.value
                    else:
                        sources = (source,)
                    for entry in sources:
                        if not isinstance(entry, yaml.MappingNode) or entry.tag != "tag:yaml.org,2002:map":
                            raise YamlError("parse", entry.start_mark)
            super().flatten_mapping(node)

        def construct_object(self, node, deep=False):
            # SafeLoader builds pairs and ordered maps without construct_mapping.
            try:
                value = super().construct_object(node, deep=deep)
            except (AttributeError, ValueError, ArithmeticError, LookupError):
                # PyYAML 6 can dereference a failed explicit timestamp match.
                if not isinstance(node, yaml.ScalarNode):
                    raise
                raise YamlError("parse", node.start_mark) from None
            ordered = node.tag == "tag:yaml.org,2002:omap"
            pairs = node.tag == "tag:yaml.org,2002:pairs"
            if isinstance(node, yaml.SequenceNode) and (ordered or (pairs and string_keys)):
                seen = set()
                for entry in node.value:
                    if isinstance(entry, yaml.MappingNode):
                        self.check_keys(entry, seen if ordered else set(), deep)
            return value

        def check_keys(self, node, seen, deep):
            for key_node, _ in node.value:
                key = self.construct_object(key_node, deep=deep)
                if string_keys and not isinstance(key, str):
                    raise YamlError("non_string_key", key_node.start_mark)
                try:
                    hash(key)
                except TypeError:
                    raise YamlError("invalid_key", key_node.start_mark) from None
                if key in seen:
                    raise YamlError("duplicate_key", key_node.start_mark)
                seen.add(key)

        def construct_mapping(self, node, deep=False):
            if isinstance(node, yaml.MappingNode):
                self.flatten_mapping(node)
                self.check_keys(node, set(), deep)
            return super().construct_mapping(node, deep=deep)

    try:
        if isinstance(source, bytes):
            source = source.decode("utf-8")
        if not isinstance(source, str):
            raise YamlError("input_type")
        return yaml.load(source, Loader=Loader)
    except YamlError:
        raise
    except UnicodeDecodeError:
        raise YamlError("encoding") from None
    except (yaml.YAMLError, ValueError, ArithmeticError, LookupError, RecursionError) as exc:
        raise YamlError("parse", getattr(exc, "problem_mark", None)) from None


def dumps(data, *, allow_unicode=True, sort_keys=False):
    yaml = _backend()
    try:
        return yaml.safe_dump(data, allow_unicode=allow_unicode, sort_keys=sort_keys)
    except (yaml.YAMLError, ValueError, TypeError, RecursionError) as exc:
        raise YamlError("serialize") from None
