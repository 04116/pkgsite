"""Python port of internal/frontend/page/page.go."""
from __future__ import annotations

import dataclasses
from typing import Any, Optional


@dataclasses.dataclass
class BasePage:
    HTMLTitle: str = ""
    MetaDescription: str = ""
    Query: str = ""
    Experiments: Any = None
    DevMode: bool = False
    LocalMode: bool = False
    AppVersionLabel: str = ""
    GoogleTagManagerID: str = ""
    AllowWideContent: bool = False
    UseResponsiveLayout: bool = False
    SearchPrompt: str = ""
    SearchMode: str = ""
    SearchModePackage: str = ""
    SearchModeSymbol: str = ""

    def SetBasePage(self, bp: "BasePage") -> None:
        bp.SearchMode = self.SearchMode
        for f in dataclasses.fields(BasePage):
            setattr(self, f.name, getattr(bp, f.name))


@dataclasses.dataclass
class ErrorPage:
    BasePage: Optional[BasePage] = None
    TemplateName: str = ""
    MessageTemplate: Any = None
    MessageData: Any = None
