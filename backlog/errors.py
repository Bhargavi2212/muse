"""Exception hierarchy and CLI exit codes (07 §4).

One sheet's failure never stops a run: SchemaError (and a sheet-level EmberError) is stored on the sheet
with its trace. The CLI maps the others to `exit_code`.
"""


class BacklogError(Exception):
    """Base for every error this package raises on purpose."""

    exit_code: int = 1


class ConfigError(BacklogError):
    """A required setting or path is missing or invalid."""

    exit_code = 2


class BudgetStop(BacklogError):
    """The next API call could take project spend past the $8.00 stop (TRD §5)."""

    exit_code = 3


class EmberError(BacklogError):
    """The Meta API gave no usable response after retries."""

    exit_code = 4


class EmberHang(EmberError):
    """Two timeouts in a row on the same call (TRD §5)."""


class SchemaError(BacklogError):
    """Ember's final JSON fails the agent-v3 schema (TRD §2.3); the sheet becomes status=error."""


class SealViolation(BacklogError):
    """The sealed keys were touched outside the rules (CLAUDE.md §2.5)."""

    exit_code = 5


class DirtyTree(BacklogError):
    """A paid command was started with uncommitted changes in backlog/ (CLAUDE.md §5)."""

    exit_code = 6
