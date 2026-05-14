"""Re-export the public API of internal.frontend.templates.templates."""
from internal.frontend.templates.templates import (
    GoTemplates,
    ParsePageTemplates,
    add,
    capitalize,
    commaseparate,
    get_templates,
    pluralize,
    queryescape,
    stripscheme,
    subtract,
    templateFuncs,
)

__all__ = [
    "GoTemplates",
    "ParsePageTemplates",
    "add",
    "capitalize",
    "commaseparate",
    "get_templates",
    "pluralize",
    "queryescape",
    "stripscheme",
    "subtract",
    "templateFuncs",
]
