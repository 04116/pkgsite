"""Python port of internal/frontend/templates/templates.go.

Loads and renders the real Go ``html/template`` files shipped under
``static/`` so the Python frontend produces the same HTML as the Go
server. ``templateFuncs`` mirrors the Go template func map.
"""
from __future__ import annotations

import functools
import logging
import os
import re
import urllib.parse
from typing import Any, Callable, Dict, Iterable, List, Tuple

import jinja2


_log = logging.getLogger("pkgsite.frontend.templates")


# ---------------------------------------------------------------------------
# Go template func equivalents (mirrors internal/frontend/server.go funcMap).
# ---------------------------------------------------------------------------


def add(i: int, j: int) -> int:
    return i + j


def subtract(i: int, j: int) -> int:
    return i - j


def pluralize(i: int, s: str) -> str:
    return s if i == 1 else s + "s"


def commaseparate(values) -> str:
    return ", ".join(values)


def stripscheme(url: str) -> str:
    idx = url.find("://")
    if idx > 0:
        return url[idx + len("://"):]
    return url


def capitalize(s: str) -> str:
    return s.title()


def queryescape(s: str) -> str:
    return urllib.parse.quote(s, safe="")


templateFuncs: Dict[str, Callable] = {
    "add": add,
    "subtract": subtract,
    "pluralize": pluralize,
    "commaseparate": commaseparate,
    "stripscheme": stripscheme,
    "capitalize": capitalize,
    "queryescape": queryescape,
}


# ---------------------------------------------------------------------------
# Go html/template -> Jinja2 transpiler.
# ---------------------------------------------------------------------------


_TAG_RE = re.compile(r"{{-?\s*(.*?)\s*-?}}", re.DOTALL)
_DEFINE_RE = re.compile(r"{{-?\s*define\s+\"([^\"]+)\"\s*-?}}", re.DOTALL)


def _strip_comments(src: str) -> str:
    return re.sub(r"{{-?\s*/\*.*?\*/\s*-?}}", "", src, flags=re.DOTALL)


def _block_ident(name: str) -> str:
    """Convert a Go template block name into a Jinja2-safe identifier."""
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


def _translate_atom(expr: str) -> str:
    """Translate a single atom or simple binary expression."""
    e = expr.strip()
    # ``$.Foo`` → ``ROOT.Foo``
    e = re.sub(r"\$\.([A-Za-z_][A-Za-z0-9_]*)", r"ROOT.\1", e)
    # ``$varname`` → ``varname`` (loop variable).
    e = re.sub(r"\$([A-Za-z_][A-Za-z0-9_]*)", r"\1", e)
    # Lone ``$`` → ``ROOT`` (when not followed by a word/dot).
    e = re.sub(r"\$(?![A-Za-z_\.])", "ROOT", e)
    # ``.Foo`` → ``Foo``
    e = re.sub(r"(?<![A-Za-z0-9_\.])\.([A-Za-z_][A-Za-z0-9_]*)", r"\1", e)
    # Lone ``.`` → ``DOT`` (current scope value, used inside ``with``).
    e = re.sub(r"(?<![A-Za-z0-9_])\.(?![A-Za-z0-9_])", "DOT", e)
    return e


def _translate_expr(expr: str) -> str:
    """Translate a Go template expression to a Jinja2 expression.

    Handles Go's prefix-call form like ``(eq X Y)``, ``(gt (len .Items) 0)``
    and ``not (eq $.X $i)`` by iteratively rewriting innermost groups.
    """
    e = _translate_atom(expr)

    binops = [
        ("eq", "=="), ("ne", "!="),
        ("lt", "<"), ("gt", ">"),
        ("le", "<="), ("ge", ">="),
    ]

    # Iteratively rewrite parenthesized function calls bottom-up.
    for _ in range(8):
        prev = e
        # ``(len X)`` -> ``(X|length)``
        e = re.sub(
            r"\(\s*len\s+([^\s\(\)]+)\s*\)",
            r"(\1|length)",
            e,
        )
        # ``(op X Y)`` -> ``(X OP Y)``
        for name, op in binops:
            e = re.sub(
                rf"\(\s*{name}\s+([^\s\(\)]+)\s+([^\s\(\)]+)\s*\)",
                rf"(\1 {op} \2)",
                e,
            )
        # ``(fn X Y ...)`` -> ``fn(X, Y, ...)`` for known template funcs.
        for fn in _KNOWN_FUNCS - {"len"}:
            e = re.sub(
                rf"\(\s*{fn}\s+([^\(\)]+?)\s*\)",
                lambda m, _fn=fn: f"{_fn}({', '.join(_split_args(m.group(1)))})",
                e,
            )
        # ``(not X)`` and ``(and X Y)`` / ``(or X Y)``.
        e = re.sub(r"\(\s*not\s+([^\(\)]+?)\s*\)", r"(not \1)", e)
        for kw in ("and", "or"):
            e = re.sub(
                rf"\(\s*{kw}\s+([^\s\(\)]+)\s+([^\s\(\)]+)\s*\)",
                rf"(\1 {kw} \2)",
                e,
            )
        if e == prev:
            break

    # Top-level (no enclosing parens) forms: ``eq X Y`` where each arg
    # may itself be a parenthesized expression or a function call
    # (already translated).
    _paren_or_atom = r"(?:[A-Za-z_]\w*\([^)]*\)|\([^)]*\)|[^\s\(\)]+)"
    for name, op in binops:
        e = re.sub(
            rf"\b{name}\s+({_paren_or_atom})\s+({_paren_or_atom})",
            rf"(\1 {op} \2)",
            e,
        )
    # Boolean-prefix forms: ``and X Y``, ``or X Y``.
    for kw in ("and", "or"):
        e = re.sub(
            rf"\b{kw}\s+({_paren_or_atom})\s+({_paren_or_atom})",
            rf"(\1 {kw} \2)",
            e,
        )

    # Bare ``len X`` outside parens.
    e = re.sub(r"\blen\s+([A-Za-z_][A-Za-z0-9_\.]*)", r"\1|length", e)
    return e.strip()


_KNOWN_FUNCS = {
    "add", "subtract", "pluralize", "commaseparate", "stripscheme",
    "capitalize", "queryescape", "urlquery", "safehtml", "html_safe",
    "html", "js", "print", "printf", "println",
    "index", "slice", "call", "len",
}


def _translate_pipe(pipe: str) -> str:
    """Translate ``X | foo | bar`` to Jinja2 ``X|foo|bar``.

    Also handles the Go function-call form ``fn arg1 arg2`` by rewriting
    it as ``arg1|fn`` (one arg) or ``fn(arg1, arg2)`` (multiple).
    """
    parts = [p.strip() for p in pipe.split("|")]
    if not parts:
        return ""
    first = parts[0].strip()
    head = _translate_funcall(first)
    for tail in parts[1:]:
        tail = tail.strip()
        if tail == "html":
            tail = "e"
        head = f"({head})|{tail}"
    return head


def _translate_funcall(expr: str) -> str:
    """Handle Go template call forms.

    The Go syntax has no parentheses on function or method calls:

      ``fn arg1 arg2``             - plain function
      ``.Pagination.URL .X .Y``    - method on a struct
      ``$v.Method .X .Y``          - method on a loop variable
      ``commaseparate X``          - template func map entry

    All of these become ``callable(arg1, arg2, ...)`` in Jinja2 (or a
    filter chain for the single-arg known-func case).
    """
    expr_s = expr.strip()
    if not expr_s:
        return ""
    # No-arg case — just a value reference.
    if " " not in expr_s and not expr_s.startswith("("):
        return _translate_expr(expr_s)

    # Binary-operator / boolean expressions are best handled by the
    # general expression translator.
    head_word = re.match(r"([A-Za-z_]\w*)\b", expr_s)
    if head_word and head_word.group(1) in {
        "eq", "ne", "lt", "gt", "le", "ge", "and", "or", "not",
    }:
        return _translate_expr(expr_s)

    # Split into head + args, respecting parens.
    parts = _split_args(expr_s)
    if len(parts) < 2:
        return _translate_expr(expr_s)
    head_raw, *args_raw = parts
    head = _translate_expr(head_raw)
    args = [_translate_expr(a) for a in args_raw]

    # Recognised filter-style template funcs.
    fn_match = re.match(r"^([A-Za-z_]\w*)$", head_raw.strip())
    if fn_match and fn_match.group(1) in _KNOWN_FUNCS:
        fn = fn_match.group(1)
        if len(args) == 1:
            return f"({args[0]}|{fn})"
        return f"{fn}({', '.join(args)})"

    # Method / dotted-name call: ``Pagination.URL(arg1, arg2, ...)``
    if re.match(r"^[A-Za-z_]\w*(\.\w+)+$", head) or head.startswith("ROOT."):
        return f"{head}({', '.join(args)})"

    # Fallback: emit Python-style call.
    return f"{head}({', '.join(args)})"


def _split_args(s: str) -> List[str]:
    """Split a Go template argument list on whitespace, respecting parens."""
    out: List[str] = []
    depth = 0
    buf: List[str] = []
    for ch in s:
        if ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth -= 1
            buf.append(ch)
        elif ch.isspace() and depth == 0:
            if buf:
                out.append("".join(buf))
                buf = []
        else:
            buf.append(ch)
    if buf:
        out.append("".join(buf))
    return out


def _go_tag_to_jinja(tag: str) -> str:
    """Translate the body of one ``{{ ... }}`` Go template tag."""
    tag = tag.strip()
    if not tag:
        return ""
    if tag.startswith("/*"):
        return ""
    if tag.startswith("define "):
        m = re.match(r"define\s+\"([^\"]+)\"", tag)
        return f"<<<DEFINE:{m.group(1)}>>>" if m else ""
    if tag == "end":
        return "<<<END>>>"
    if tag == "else":
        return "{% else %}"
    if tag.startswith("else if "):
        cond = _translate_expr(tag[len("else if "):])
        return f"{{% elif {cond} %}}"
    if tag.startswith("if "):
        cond = _translate_expr(tag[len("if "):])
        return f"<<<IF>>>{{% if {cond} %}}"
    if tag.startswith("range "):
        body = tag[len("range "):]
        m = re.match(r"\$([A-Za-z_]\w*)\s*,\s*\$([A-Za-z_]\w*)\s*:=\s*(.+)", body)
        if m:
            i, v, items = m.group(1), m.group(2), _translate_expr(m.group(3))
            return f"<<<RANGE>>>{{% for {i}, {v} in ({items})|with_index %}}"
        m = re.match(r"\$([A-Za-z_]\w*)\s*:=\s*(.+)", body)
        if m:
            v, items = m.group(1), _translate_expr(m.group(2))
            return f"<<<RANGE>>>{{% for {v} in ({items}) %}}"
        items = _translate_expr(body)
        return f"<<<RANGE_IMPLICIT>>>{{% for ITEM_IMPL in ({items}) %}}"
    if tag.startswith("with "):
        cond = _translate_expr(tag[len("with "):])
        # ``{{with X}}{{.}}{{end}}`` re-scopes ``.`` to ``X``. We approximate
        # that by binding ``DOT`` to the expression.
        return f"<<<WITH>>>{{% if {cond} %}}{{% set DOT = {cond} %}}"
    if tag.startswith("block "):
        m = re.match(r"block\s+\"([^\"]+)\"\s*(.+)?", tag)
        if not m:
            return ""
        name = m.group(1)
        # ``{{block "X" .}}body{{end}}`` is rendered the same way as
        # ``{{template "X" .}}``; the inline body is captured during the
        # first pass and registered as a fallback ``define``.
        return f"<<<BLOCK_START:{name}>>>"
    if tag.startswith("template "):
        m = re.match(r"template\s+\"([^\"]+)\"\s*(.*)", tag)
        if not m:
            return ""
        name = m.group(1)
        ctx_arg = m.group(2).strip()
        if ctx_arg and ctx_arg != ".":
            ctx_expr = _translate_expr(ctx_arg)
            return f"{{{{ render_template('{name}', merge_ctx(_ctx, {ctx_expr})) }}}}"
        return f"{{{{ render_template('{name}', _ctx) }}}}"

    # ``{{$var := expr}}`` — variable assignment.
    m = re.match(r"\$([A-Za-z_]\w*)\s*:=\s*(.+)", tag)
    if m:
        name = m.group(1)
        value = _translate_funcall(m.group(2))
        return f"{{% set {name} = {value} %}}"
    # Standalone expression — wrap in {{ ... }}.
    return f"{{{{ {_translate_pipe(tag)}|to_safe }}}}"


def _go_to_jinja(src: str) -> str:
    """Convert one Go template fragment to Jinja2."""
    src = _strip_comments(src)
    out: List[str] = []
    i = 0
    stack: List[str] = []
    for m in _TAG_RE.finditer(src):
        out.append(src[i:m.start()])
        tag_out = _go_tag_to_jinja(m.group(1))
        if tag_out.startswith("<<<IF>>>"):
            stack.append("if")
            out.append(tag_out[len("<<<IF>>>"):])
        elif tag_out.startswith("<<<RANGE_IMPLICIT>>>"):
            stack.append("for_implicit")
            out.append(tag_out[len("<<<RANGE_IMPLICIT>>>"):])
        elif tag_out.startswith("<<<RANGE>>>"):
            stack.append("for")
            out.append(tag_out[len("<<<RANGE>>>"):])
        elif tag_out.startswith("<<<WITH>>>"):
            stack.append("if")
            out.append(tag_out[len("<<<WITH>>>"):])
        elif tag_out.startswith("<<<BLOCK_START:"):
            name = tag_out[len("<<<BLOCK_START:"):-3]
            stack.append(f"block:{name}")
            # Swallow the inline default; it has been registered as a
            # fallback ``define`` during the discovery pass.
            out.append(f"{{# block-default-start: {name} #}}{{# noqa: ")
        elif tag_out == "<<<END>>>":
            kind = stack.pop() if stack else "if"
            if kind in ("for", "for_implicit"):
                out.append("{% endfor %}")
            elif kind.startswith("block:"):
                name = kind.split(":", 1)[1]
                out.append(
                    f" #}}{{{{ render_template('{name}', _ctx) }}}}"
                )
            else:
                out.append("{% endif %}")
        elif tag_out.startswith("<<<DEFINE:"):
            out.append("")
        else:
            if stack and stack[-1] == "for_implicit":
                tag_out = re.sub(
                    r"{{ ([A-Za-z_]\w+)\b",
                    lambda mm: f"{{{{ ITEM_IMPL.{mm.group(1)}",
                    tag_out,
                )
            out.append(tag_out)
        i = m.end()
    out.append(src[i:])
    return "".join(out)


# ---------------------------------------------------------------------------
# Defines extraction.
# ---------------------------------------------------------------------------


def _split_defines(src: str) -> Dict[str, str]:
    """Split *src* into ``{name: body}`` chunks via ``{{define}}...{{end}}``."""
    out: Dict[str, str] = {}
    pos = 0
    while True:
        dm = _DEFINE_RE.search(src, pos)
        if not dm:
            break
        name = dm.group(1)
        depth = 1
        j = dm.end()
        while depth > 0:
            m = _TAG_RE.search(src, j)
            if not m:
                break
            inside = m.group(1).strip()
            if inside.startswith(("if ", "range ", "with ", "block ", "define ")):
                depth += 1
            elif inside == "end":
                depth -= 1
                if depth == 0:
                    out[name] = src[dm.end():m.start()]
                    j = m.end()
                    break
            j = m.end()
        pos = j
    return out


_BLOCK_RE = re.compile(r"{{-?\s*block\s+\"([^\"]+)\"\s*[^}]*-?}}", re.DOTALL)


def _split_block_defaults(src: str) -> Dict[str, str]:
    """Extract inline ``{{block "X" .}}default{{end}}`` defaults as ``{X: default}``."""
    out: Dict[str, str] = {}
    pos = 0
    while True:
        bm = _BLOCK_RE.search(src, pos)
        if not bm:
            break
        name = bm.group(1)
        depth = 1
        j = bm.end()
        while depth > 0:
            m = _TAG_RE.search(src, j)
            if not m:
                break
            inside = m.group(1).strip()
            if inside.startswith(("if ", "range ", "with ", "block ", "define ")):
                depth += 1
            elif inside == "end":
                depth -= 1
                if depth == 0:
                    out[name] = src[bm.end():m.start()]
                    j = m.end()
                    break
            j = m.end()
        pos = j
    return out


# ---------------------------------------------------------------------------
# Template registry / renderer.
# ---------------------------------------------------------------------------


class GoTemplates:
    """Loads Go html/template files and renders them via Jinja2."""

    def __init__(self, roots: Iterable[str]) -> None:
        self.roots = [os.path.abspath(r) for r in roots]
        self._sources: Dict[str, str] = {}
        self._env = jinja2.Environment(
            variable_start_string="{{",
            variable_end_string="}}",
            block_start_string="{%",
            block_end_string="%}",
            comment_start_string="{#",
            comment_end_string="#}",
            autoescape=False,
            keep_trailing_newline=True,
            extensions=["jinja2.ext.do"],
            # Go's html/template renders missing fields as the zero value
            # (typically the empty string). Mirror that with ChainableUndefined.
            undefined=jinja2.ChainableUndefined,
        )
        self._env.filters["urlquery"] = lambda s: urllib.parse.quote(s or "", safe="")
        self._env.filters["html_safe"] = lambda s: jinja2.Markup(s or "")
        self._env.filters["to_safe"] = _to_safe
        self._env.filters["with_index"] = lambda seq: list(enumerate(seq or []))
        self._env.filters["safehtml"] = lambda s: jinja2.Markup(s or "")
        # Go template ``len`` filter (Python's ``length`` filter).
        self._env.filters["len"] = lambda v: len(v) if v is not None else 0
        # ``not`` filter for Jinja2 chains.
        self._env.filters["not"] = lambda v: not v
        # ``{{template "name" expr}}`` invokes ``name`` with ``expr`` as the
        # current scope. We merge it with the outer ctx so nested templates
        # see both their explicit data and the global page state.
        self._env.globals["merge_ctx"] = _merge_ctx
        for k, fn in templateFuncs.items():
            self._env.filters[k] = fn
            self._env.globals[k] = fn
        self._discover()

    def _discover(self) -> None:
        # First pass: read every .tmpl into memory along with the
        # directory name (used as the "page" key).
        files_seen: List[Tuple[str, str, str]] = []  # (page, fn, src)
        for root in self.roots:
            if not os.path.isdir(root):
                continue
            root_abs = os.path.abspath(root)
            is_shared_root = root_abs.rstrip(os.sep).endswith("shared")
            for dirpath, _dirs, files in os.walk(root):
                for fn in files:
                    if not fn.endswith(".tmpl"):
                        continue
                    full = os.path.join(dirpath, fn)
                    rel = os.path.relpath(full, root_abs)
                    if is_shared_root:
                        page = "_shared"
                    elif os.sep in rel:
                        page = rel.split(os.sep, 1)[0]
                    else:
                        page = "_shared"
                    try:
                        with open(full, "r", encoding="utf-8") as fh:
                            files_seen.append((page, fn, fh.read()))
                    except OSError as e:  # pragma: no cover — defensive
                        _log.warning("templates: can't read %s: %s", full, e)
        # Second pass: register all defines. Shared defines go to ``_sources``;
        # per-page defines also go into ``self._page_overrides[page]``.
        self._page_overrides: Dict[str, Dict[str, str]] = {}
        for page, fn, src in files_seen:
            defines = _split_defines(src)
            if not defines:
                stem = os.path.splitext(fn)[0]
                self._sources[stem] = src
                continue
            for name, body in defines.items():
                if page == "_shared":
                    self._sources[name] = body
                else:
                    self._page_overrides.setdefault(page, {})[name] = body
                    # Last-write-wins fallback for callers that don't pass a
                    # page name (e.g. legacy code paths).
                    self._sources.setdefault(name, body)
        # Third pass: register block defaults if not already overridden.
        for _page, _fn, src in files_seen:
            for name, body in _split_block_defaults(src).items():
                self._sources.setdefault(name, body)

    def has(self, name: str) -> bool:
        return name in self._sources

    def pages(self) -> List[str]:
        return sorted(self._page_overrides.keys())

    @functools.lru_cache(maxsize=512)
    def _compile_source(self, key: str, src: str) -> jinja2.Template:
        translated = _go_to_jinja(src)
        try:
            return self._env.from_string(translated)
        except jinja2.TemplateSyntaxError as e:
            _log.error("templates: compile %r failed at line %d: %s",
                          key, e.lineno or -1, e.message)
            _log.debug("template %r translated source:\n%s", key, translated)
            raise

    def render(self, name: str, context: Dict[str, Any], page: str = "") -> str:
        """Render the named template, returning the resulting HTML.

        Per-page defines (``page="about"`` etc.) override shared ones.
        """
        env_ctx = dict(context)
        env_ctx.setdefault("ROOT", _AttrDict(env_ctx))
        overrides = self._page_overrides.get(page, {}) if page else {}
        # The lookup function falls back through page overrides -> shared.
        def _resolve(n: str) -> str:
            return overrides.get(n, self._sources.get(n, ""))

        def _render_named(n: str, ctx2: Dict[str, Any]) -> str:
            src = _resolve(n)
            if not src:
                return ""
            return self._render_one(n, src, ctx2, page=page)

        env_ctx["render_template"] = _render_named
        env_ctx["render_block"] = _render_block
        env_ctx["_ctx"] = env_ctx
        src = _resolve(name)
        return self._render_one(name, src, env_ctx, page=page)

    def _render_one(self, name: str, src: str, ctx: Dict[str, Any], page: str = "") -> str:
        try:
            tmpl = self._compile_source(f"{page}:{name}", src)
            return tmpl.render(**ctx)
        except (jinja2.TemplateError, AttributeError, TypeError) as e:
            _log.warning("templates.render(%s, page=%s): %s", name, page, e)
            return f"<!-- template render error in '{name}': {e} -->"


class _AttrDict(dict):
    """dict subclass that supports ``obj.key`` access (mirrors Go's ``.X``)."""

    def __getattr__(self, name: str) -> Any:
        v = self.get(name, "")
        return v


def _to_safe(v: Any) -> Any:
    if v is None:
        return ""
    return v


def _render_block(name: str, default: str, ctx: Dict[str, Any]) -> str:
    override = ctx.get(f"_block_override_{name}")
    if override is not None:
        return override
    return default


def _merge_ctx(outer: Dict[str, Any], inner: Any) -> Dict[str, Any]:
    """Merge *inner* (the explicit arg to ``{{template "x" inner}}``) into *outer*."""
    merged = dict(outer or {})
    if inner is None:
        return merged
    if isinstance(inner, dict):
        merged.update(inner)
        return merged
    # Expose dataclass / object fields as top-level template vars.
    if hasattr(inner, "__dict__"):
        for k, v in vars(inner).items():
            if not k.startswith("_"):
                merged[k] = v
        return merged
    # Fallback: bind to ``DOT`` so ``{{.}}`` works inside the called template.
    merged["DOT"] = inner
    return merged


# ---------------------------------------------------------------------------
# Singleton + helpers.
# ---------------------------------------------------------------------------


@functools.lru_cache(maxsize=1)
def get_templates() -> GoTemplates:
    here = os.path.abspath(os.path.dirname(__file__))
    # internal/frontend/templates -> pkgsite repo root.
    repo_root = os.path.abspath(os.path.join(here, "..", "..", ".."))
    return GoTemplates([
        os.path.join(repo_root, "static", "frontend"),
        os.path.join(repo_root, "static", "shared"),
    ])


def ParsePageTemplates(fsys: Any = None) -> Dict[str, object]:
    """Return the loaded templates by name (mirrors Go's API surface)."""
    return dict(get_templates()._sources)


__all__ = [
    "templateFuncs",
    "add",
    "subtract",
    "pluralize",
    "commaseparate",
    "stripscheme",
    "capitalize",
    "queryescape",
    "ParsePageTemplates",
    "GoTemplates",
    "get_templates",
]
