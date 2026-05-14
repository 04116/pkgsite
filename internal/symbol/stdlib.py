"""Python port of internal/symbol/stdlib.go.

Lookup tables for stdlib symbol-history reconciliation:
``pathToExceptions`` and ``pathToEmbeddedMethods``. The Go file has all
symbols unexported; we expose them by their original lowercase names so
``compare.py`` can consume them, plus uppercase aliases for outside use.
"""
from __future__ import annotations

from typing import Dict, Set


# True-set: ignore these symbols entirely when comparing the api/goN.txt files.
pathToExceptions: Dict[str, Set[str]] = {
    "encoding/json": {"RawMessage.MarshalJSON"},
    "syscall": {
        "RawSockaddrInet6",
        "RawSockaddrInet6.Addr",
        "RawSockaddrInet6.Flowinfo",
        "RawSockaddrInet6.Port",
        "RawSockaddrInet6.Scope_id",
        "RawSockaddrUnix",
        "TimespecToNsec",
        "NsecToTimespec",
    },
}


# name -> first-version-introduced; value is a stable version string.
pathToEmbeddedMethods: Dict[str, Dict[str, str]] = {
    "archive/zip": {
        "ReadCloser.RegisterDecompressor": "v1.6.0",
        "ReadCloser.Open": "v1.16.0",
    },
    "bufio": {
        "ReadWriter.ReadFrom": "v1.1.0",
        "ReadWriter.WriteTo": "v1.1.0",
        "ReadWriter.Discard": "v1.5.0",
    },
    "crypto/rsa": {
        "PrivateKey.Size": "v1.11.0",
    },
    "debug/dwarf": {
        "UnsupportedType.Common": "v1.13.0",
        "UnsupportedType.Size": "v1.13.0",
        "UnspecifiedType.Common": "v1.4.0",
        "UnspecifiedType.Size": "v1.4.0",
        "UnspecifiedType.Basic": "v1.4.0",
        "UnspecifiedType.String": "v1.4.0",
    },
    "debug/macho": {
        "FatArch.Close": "v1.3.0",
        "FatArch.DWARF": "v1.3.0",
        "FatArch.ImportedLibraries": "v1.3.0",
        "FatArch.ImportedSymbols": "v1.3.0",
        "FatArch.Section": "v1.3.0",
        "FatArch.Segment": "v1.3.0",
        "Rpath.Raw": "v1.10.0",
    },
    "debug/plan9obj": {
        "Section.ReadAt": "v1.3.0",
    },
    "go/types": {
        "Checker.ObjectOf": "v1.5.0",
        "Checker.TypeOf": "v1.5.0",
    },
    "image": {
        "NYCbCrA.Bounds": "v1.6.0",
        "NYCbCrA.COffset": "v1.6.0",
        "NYCbCrA.YCbCrAt": "v1.6.0",
        "NYCbCrA.YOffset": "v1.6.0",
    },
    "os/exec": {
        "ExitError.ExitCode": "v1.12.0",
    },
    "runtime": {
        "BlockProfileRecord.Stack": "v1.1.0",
    },
    "text/template": {
        "Template.ErrorContext": "v1.1.0",
        "Template.Copy": "v1.2.0",
    },
    "text/template/parse": {
        "ActionNode.Position": "v1.1.0",
        "BoolNode.Position": "v1.1.0",
        "BranchNode.Position": "v1.1.0",
        "ChainNode.Position": "v1.1.0",
        "ChainNode.Type": "v1.1.0",
        "CommandNode.Position": "v1.1.0",
        "CommentNode.Position": "v1.16.0",
        "CommentNode.Type": "v1.16.0",
        "DotNode.Position": "v1.1.0",
        "FieldNode.Position": "v1.1.0",
        "IdentifierNode.Position": "v1.1.0",
        "IfNode.Position": "v1.1.0",
        "ListNode.Position": "v1.1.0",
        "NilNode.Position": "v1.1.0",
        "NumberNode.Position": "v1.1.0",
        "PipeNode.Position": "v1.1.0",
        "RangeNode.Position": "v1.1.0",
        "StringNode.Position": "v1.1.0",
        "TemplateNode.Position": "v1.1.0",
        "TextNode.Position": "v1.1.0",
        "VariableNode.Position": "v1.1.0",
        "WithNode.Position": "v1.1.0",
    },
}
