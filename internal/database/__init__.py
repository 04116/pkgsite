"""Re-export the public API of the ``internal.database`` Python port.

Mirrors Go's ``package database`` symbols across the package's modules.
``copy`` is imported for its side effect of attaching ``CopyInsert`` /
``CopyUpsert`` methods onto ``DB``.
"""
from internal.database.database import (  # noqa: F401
    DB,
    IsolationLevel,
    LevelDefault,
    LevelReadCommitted,
    LevelRepeatableRead,
    LevelSerializable,
    OnConflictDoNothing,
    Open,
    New,
    Row,
    Rows,
    Collect1,
    NullIsEmpty,
    buildBulkUpdateQuery,
    buildInsertQuery,
    buildUpsertConflictAction,
    isRetryable,
    isSerializationFailure,
    maxBulkUpdateArrayLen,
    redactPassword,
)
from internal.database.dbutil import (  # noqa: F401
    ConnectAndExecute,
    CreateDB,
    CreateDBIfNotExists,
    DBConnURI,
    DropDB,
    MultiErr,
    ResetDB,
    TryToMigrate,
)
from internal.database.logging import (  # noqa: F401
    QueryLoggingDisabled,
    generateLoggingID,
    logQuery,
)
from internal.database.driver import RegisterOCWrapper  # noqa: F401
from internal.database.reflect import (  # noqa: F401
    CollectStructPtrs,
    CollectStructs,
    NullPtr,
    StructScanner,
)
from internal.database import copy as _copy_module  # noqa: F401
from internal.database.copy import (  # noqa: F401
    CopyFromChan,
    CopyFromSource,
    RowItem,
)
