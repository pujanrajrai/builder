"""What algorithm code may contain. Checked before it runs (in the sandbox) and when it is
saved (in the admin, for a clear message). Stdlib only: used on both sides."""
import ast

# double-underscore names that are harmless (writing small classes)
SAFE_DUNDERS = frozenset({
    "__init__", "__repr__", "__str__", "__len__", "__iter__", "__next__", "__contains__", "__getitem__",
    "__setitem__", "__eq__", "__ne__", "__lt__", "__le__", "__gt__", "__ge__", "__hash__", "__bool__",
    "__add__", "__sub__", "__mul__", "__truediv__", "__name__", "__doc__", "__enter__", "__exit__",
})
# internals that lead from an object to the interpreter (frames, code, globals)
BLOCKED_ATTRS = frozenset({
    "gi_frame", "gi_code", "gi_yieldfrom", "cr_frame", "cr_code", "cr_await", "ag_frame", "ag_code", "ag_await",
    "f_globals", "f_locals", "f_builtins", "f_back", "f_code", "f_trace", "tb_frame", "tb_next",
    "co_code", "co_consts", "co_names", "mro", "format_map",
    # str.format / str.format_map read attributes named in a string: "{0.__class__}".format(x)
    "format",
})
MAX_CODE = 50_000


class PolicyError(Exception):
    def __init__(self, msg, line=None):
        super().__init__(msg)
        self.line = line


def name_ok(name):
    name = str(name)
    if name in BLOCKED_ATTRS:
        return False
    return not name.startswith("_") or name in SAFE_DUNDERS


def check(code):
    """Raises SyntaxError or PolicyError. Returns the parsed tree."""
    if len(code) > MAX_CODE:
        raise PolicyError(f"Code is longer than {MAX_CODE:,} characters.")
    tree = ast.parse(code, "<algorithm>", "exec")
    for node in ast.walk(tree):
        line = getattr(node, "lineno", None)
        if isinstance(node, ast.Attribute) and node.attr == "format":
            raise PolicyError("“.format()” is not allowed in algorithms: use an f-string, like f\"{name} has {n}\".", line)
        if isinstance(node, ast.Attribute) and not name_ok(node.attr):
            raise PolicyError(f"“.{node.attr}” is not allowed in algorithms.", line)
        if isinstance(node, ast.MatchClass) and not all(name_ok(a) for a in node.kwd_attrs):
            # case object(__class__=c): reads the attribute like obj.__class__
            raise PolicyError("Attributes starting with _ can't be matched.", line)
        if isinstance(node, ast.Name) and node.id.startswith("__") and node.id not in SAFE_DUNDERS:
            raise PolicyError(f"“{node.id}” is not allowed in algorithms.", line)
        if isinstance(node, ast.Import) and any(a.name.split(".")[0].startswith("_") for a in node.names):
            raise PolicyError("Modules starting with _ can't be imported.", line)
        if isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").startswith("_")
                                                 or any(a.name.startswith("_") for a in node.names)):
            raise PolicyError("That import is not allowed.", line)
        if isinstance(node, (ast.Global, ast.Nonlocal)) and any(n.startswith("_") for n in node.names):
            raise PolicyError("Names starting with _ can't be global.", line)
        if isinstance(node, (ast.AsyncFunctionDef, ast.Await, ast.AsyncFor, ast.AsyncWith)):
            raise PolicyError("async code is not supported.", line)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "{" in node.value and "._" in node.value:
            # "{0.__class__}".format(x): attribute lookups hidden in format strings
            raise PolicyError("Format strings can't reach attributes starting with _.", line)
    return tree
