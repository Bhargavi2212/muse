"""07 §4: exception hierarchy and CLI exit codes."""

import pytest

from backlog import errors


@pytest.mark.parametrize(
    ("cls", "code"),
    [
        (errors.ConfigError, 2),
        (errors.BudgetStop, 3),
        (errors.EmberError, 4),
        (errors.EmberHang, 4),
        (errors.SealViolation, 5),
        (errors.DirtyTree, 6),
    ],
)
def test_exit_codes(cls: type[errors.BacklogError], code: int) -> None:
    assert cls.exit_code == code


def test_hierarchy() -> None:
    assert issubclass(errors.EmberHang, errors.EmberError)
    for cls in (
        errors.ConfigError,
        errors.BudgetStop,
        errors.EmberError,
        errors.SchemaError,
        errors.SealViolation,
        errors.DirtyTree,
    ):
        assert issubclass(cls, errors.BacklogError)


def test_schema_error_is_per_sheet_not_a_run_exit() -> None:
    # 07 §4: a SchemaError marks one sheet as error; the run continues, so it has no exit code of its own.
    assert errors.SchemaError.exit_code == errors.BacklogError.exit_code == 1
