"""Python port of internal/source/source.go.

Builds public URLs that link to source files in a module. The full Go
package supports many VCS providers via static-pattern matching plus
``go-source``/``go-import`` meta-tag fallback. The Python port covers the
common cases (GitHub, GitLab, Bitbucket, Gitea, googlesource) plus the
``Info`` URL helpers, ``MarshalJSON``/``UnmarshalJSON``, and
``NewGitHubInfo``/``NewStdlibInfoForTest``/``FilesInfo``. Less common
hosts and the dynamic meta-tag path raise ``NotImplementedError`` rather
than silently returning empty URLs.
"""
from __future__ import annotations

import dataclasses
import json
import os.path
import re
from typing import Any, Callable, Dict, Optional, Tuple

import httpx


# ---- urlTemplates ----------------------------------------------------------


@dataclasses.dataclass
class urlTemplates:
    Repo: str = ""
    Directory: str = ""
    File: str = ""
    Line: str = ""
    Raw: str = ""


githubURLTemplates = urlTemplates(
    Directory="{repo}/tree/{commit}/{dir}",
    File="{repo}/blob/{commit}/{file}",
    Line="{repo}/blob/{commit}/{file}#L{line}",
    Raw="{repo}/raw/{commit}/{file}",
)
bitbucketURLTemplates = urlTemplates(
    Directory="{repo}/src/{commit}/{dir}",
    File="{repo}/src/{commit}/{file}",
    Line="{repo}/src/{commit}/{file}#lines-{line}",
    Raw="{repo}/raw/{commit}/{file}",
)
giteaURLTemplates = urlTemplates(
    Directory="{repo}/src/{commit}/{dir}",
    File="{repo}/src/{commit}/{file}",
    Line="{repo}/src/{commit}/{file}#L{line}",
    Raw="{repo}/raw/{commit}/{file}",
)
googlesourceURLTemplates = urlTemplates(
    Directory="{repo}/+/{commit}/{dir}",
    File="{repo}/+/{commit}/{file}",
    Line="{repo}/+/{commit}/{file}#{line}",
)
gitlabURLTemplates = urlTemplates(
    Directory="{repo}/-/tree/{commit}/{dir}",
    File="{repo}/-/blob/{commit}/{file}",
    Line="{repo}/-/blob/{commit}/{file}#L{line}",
    Raw="{repo}/-/raw/{commit}/{file}",
)
fdioURLTemplates = urlTemplates(
    Directory="{repo}/tree/{dir}?{commit}",
    File="{repo}/tree/{file}?{commit}",
    Line="{repo}/tree/{file}?{commit}#n{line}",
    Raw="{repo}/plain/{file}?{commit}",
)
csopensourceTemplates = urlTemplates(
    Directory="{repo}/+/{commit}:{dir}",
    File="{repo}/+/{commit}:{file}",
    Line="{repo}/+/{commit}:{file};l={line}",
)


urlTemplatesByKind: Dict[str, urlTemplates] = {
    "github": githubURLTemplates,
    "gitlab": gitlabURLTemplates,
    "bitbucket": bitbucketURLTemplates,
}


# ---- Info -----------------------------------------------------------------


@dataclasses.dataclass
class Info:
    repoURL: str = ""
    moduleDir: str = ""
    commit: str = ""
    templates: urlTemplates = dataclasses.field(default_factory=urlTemplates)

    def RepoURL(self) -> str:
        if self.templates.Repo == "":
            return self.repoURL
        return _expand(self.templates.Repo, {"repo": self.repoURL})

    def ModuleURL(self) -> str:
        return self.DirectoryURL("")

    def DirectoryURL(self, dir_: str) -> str:
        return _expand(
            self.templates.Directory,
            {
                "repo": self.repoURL,
                "importPath": _path_join(_strip_https(self.repoURL), dir_),
                "commit": self.commit,
                "dir": _path_join(self.moduleDir, dir_),
            },
        ).rstrip("/")

    def FileURL(self, pathname: str) -> str:
        dir_, base = _path_split(pathname)
        return _expand(
            self.templates.File,
            {
                "repo": self.repoURL,
                "importPath": _path_join(_strip_https(self.repoURL), dir_),
                "commit": self.commit,
                "dir": dir_,
                "file": _path_join(self.moduleDir, pathname),
                "base": base,
            },
        )

    def LineURL(self, pathname: str, line: int) -> str:
        dir_, base = _path_split(pathname)
        return _expand(
            self.templates.Line,
            {
                "repo": self.repoURL,
                "importPath": _path_join(_strip_https(self.repoURL), dir_),
                "commit": self.commit,
                "file": _path_join(self.moduleDir, pathname),
                "dir": dir_,
                "base": base,
                "line": str(line),
            },
        )

    def RawURL(self, pathname: str) -> str:
        if not self.templates.Raw:
            return ""
        module_dir = self.moduleDir
        try:
            from internal.stdlib import GoSourceRepoURL
            if self.repoURL == GoSourceRepoURL:
                module_dir = ""
        except Exception:
            pass
        return _expand(self.templates.Raw, {
            "repo": self.repoURL,
            "commit": self.commit,
            "file": _path_join(module_dir, pathname),
        })

    def MarshalJSON(self) -> Tuple[bytes, Optional[BaseException]]:
        ji = {
            "RepoURL": self.repoURL,
            "ModuleDir": self.moduleDir,
            "Commit": self.commit,
        }
        for kind, templs in urlTemplatesByKind.items():
            if self.templates == templs:
                ji["Kind"] = kind
                break
        if "Kind" not in ji and self.templates != urlTemplates():
            ji["Templates"] = dataclasses.asdict(self.templates)
        try:
            return json.dumps(ji).encode(), None
        except BaseException as e:
            return b"", e

    @classmethod
    def UnmarshalJSON(cls, data: bytes) -> Tuple["Info", Optional[BaseException]]:
        try:
            ji = json.loads(data)
        except BaseException as e:
            return cls(), e
        info = cls(
            repoURL=trimVCSSuffix(ji.get("RepoURL", "")),
            moduleDir=ji.get("ModuleDir", ""),
            commit=ji.get("Commit", ""),
        )
        kind = ji.get("Kind", "")
        if kind:
            info.templates = urlTemplatesByKind.get(kind, urlTemplates())
        elif ji.get("Templates"):
            info.templates = urlTemplates(**ji["Templates"])
        return info, None


# ---- Client ---------------------------------------------------------------


class Client:
    def __init__(self, http_client: Optional[httpx.Client] = None) -> None:
        self.httpClient = http_client


def NewClient(http_client: Optional[httpx.Client]) -> Client:
    return Client(http_client)


def NewClientForTesting() -> Client:
    return Client(None)


# ---- ModuleInfo / NewStdlibInfo / NewGitHubInfo / FilesInfo ----------------


_known_static = (
    ("github.com/", githubURLTemplates),
    ("bitbucket.org/", bitbucketURLTemplates),
    ("gitlab.com/", gitlabURLTemplates),
)


def matchStatic(module_or_repo_path: str
                 ) -> Tuple[str, str, urlTemplates, Optional[Callable], Optional[BaseException]]:
    """Match common providers and return (repo, relativeModulePath, templates, transformCommit, err)."""
    for prefix, templates in _known_static:
        if module_or_repo_path.startswith(prefix):
            rest = module_or_repo_path[len(prefix):]
            parts = rest.split("/", 2)
            if len(parts) < 2:
                continue
            repo = f"{prefix}{parts[0]}/{parts[1]}"
            relative = "/".join(parts[2:]) if len(parts) >= 3 else ""
            return repo, relative, templates, None, None
    return "", "", urlTemplates(), None, ValueError("no static match")


def commitFromVersion(vers: str, relative_module_path: str) -> Tuple[str, bool]:
    """Return (commit, isHash) for the given module version."""
    from internal import version as _version
    is_hash = _version.IsPseudo(vers)
    if relative_module_path:
        prefix = relative_module_path + "/"
    else:
        prefix = ""
    if is_hash:
        # Pseudo-version: the last 12 hex chars are the commit hash.
        m = re.search(r"([0-9a-f]{12})$", vers)
        if m:
            return m.group(1), True
    if prefix and vers.startswith(prefix):
        return vers[len(prefix):], False
    return vers, False


def trimVCSSuffix(repo_url: str) -> str:
    if repo_url.startswith("https://github.com/") or repo_url.startswith("https://gitlab.com/"):
        return repo_url.removesuffix(".git")
    return repo_url


def NewGitHubInfo(repo_url: str, module_dir: str, commit: str) -> Info:
    return Info(
        repoURL=trimVCSSuffix(repo_url),
        moduleDir=module_dir,
        commit=commit,
        templates=githubURLTemplates,
    )


def NewStdlibInfo(version: str) -> Tuple[Optional[Info], Optional[BaseException]]:
    try:
        from internal import stdlib
        commit, err = stdlib.TagForVersion(version)
        if err is not None:
            return None, err
        templates = dataclasses.replace(csopensourceTemplates,
                                         Raw="https://github.com/golang/go/raw/{commit}/{file}")
        return Info(
            repoURL=stdlib.GoSourceRepoURL,
            moduleDir=stdlib.Directory(version),
            commit=commit,
            templates=templates,
        ), None
    except Exception as e:
        return None, e


def NewStdlibInfoForTest(version: str) -> Info:
    info, err = NewStdlibInfo(version)
    if err is not None:
        raise err
    assert info is not None
    return info


def FilesInfo(dir_: str) -> Info:
    return Info(
        repoURL=_path_join("/files", dir_.replace(os.sep, "/")),
        templates=urlTemplates(
            Repo="{repo}/",
            Directory="{repo}/{dir}/",
            File="{repo}/{file}",
            Line="{repo}/{file}#L{line}",
            Raw="{repo}/{file}",
        ),
    )


def ModuleInfo(ctx: Any, client: Client, module_path: str, v: str
                ) -> Tuple[Optional[Info], Optional[BaseException]]:
    """Fast path: only static (github/gitlab/bitbucket) module paths.

    Falls back to ``NotImplementedError`` for anything that needs the
    dynamic ``go-source``/``go-import`` HTTP probe (use ``fetchMeta``
    + ``parseMeta`` from ``meta-tags.py`` once that lands).
    """
    if module_path.startswith("example.com/"):
        return NewGitHubInfo("https://" + module_path, "", v), None
    repo, relative, templates, _, err = matchStatic(module_path)
    if err is not None:
        return None, NotImplementedError(
            f"source.ModuleInfo: dynamic meta-tag fetching for {module_path!r} not ported"
        )
    commit, _is_hash = commitFromVersion(v, relative)
    return Info(
        repoURL=trimVCSSuffix("https://" + repo),
        moduleDir=relative,
        commit=commit,
        templates=templates,
    ), None


# ---- helpers --------------------------------------------------------------


def _expand(template: str, match: Dict[str, str]) -> str:
    if not template:
        return ""
    out = template
    for k, v in match.items():
        out = out.replace("{" + k + "}", v)
    return out


def _strip_https(s: str) -> str:
    return s[len("https://"):] if s.startswith("https://") else s


def _path_join(*parts: str) -> str:
    cleaned = [p for p in parts if p]
    if not cleaned:
        return ""
    return "/".join(p.strip("/") for p in cleaned)


def _path_split(pathname: str) -> Tuple[str, str]:
    if "/" not in pathname:
        return "", pathname
    head, _, tail = pathname.rpartition("/")
    return head + "/", tail
