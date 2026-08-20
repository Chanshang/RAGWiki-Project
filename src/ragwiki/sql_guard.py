from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from .errors import RAGWikiError


class SqlPolicyError(RAGWikiError):
    """A candidate query violated the SQLite read-only query contract."""

    def __init__(self, message: str) -> None:
        super().__init__("sql_policy_violation", message)


@dataclass(frozen=True)
class QueryPolicy:
    allowed_tables: frozenset[str]


DEFAULT_QUERY_POLICY = QueryPolicy(frozenset({"workspace_activity", "project_tasks"}))


def validate_readonly_sql(sql: str, parameters: Mapping[str, object], policy: QueryPolicy) -> str:
    """Parse and validate one SQLite ``SELECT`` statement with an AST allow-list.

    This module intentionally validates rather than executes SQL. Production callers
    still need a least-privilege, read-only database identity and query limits.
    """
    statement = sql.strip()
    if not statement:
        raise SqlPolicyError("empty SQL is not allowed")
    if "--" in statement or "/*" in statement or "*/" in statement:
        raise SqlPolicyError("SQL comments are not allowed")
    try:
        expressions = sqlglot.parse(statement, read="sqlite")
    except ParseError as exc:
        raise SqlPolicyError("SQL could not be parsed as SQLite") from exc
    if len(expressions) != 1:
        raise SqlPolicyError("only one SQL statement is allowed")
    expression = expressions[0]
    if not isinstance(expression, exp.Select):
        raise SqlPolicyError("only SELECT or WITH ... SELECT queries are allowed")
    if expression.find(exp.Into):
        raise SqlPolicyError("SELECT INTO is not allowed")

    cte_names = {cte.alias_or_name.lower() for cte in expression.ctes}
    referenced = {table.name.lower() for table in expression.find_all(exp.Table) if table.name.lower() not in cte_names}
    if not referenced:
        raise SqlPolicyError("query must reference an allowed table")
    unknown = referenced - {table.lower() for table in policy.allowed_tables}
    if unknown:
        raise SqlPolicyError(f"table is outside the allow-list: {', '.join(sorted(unknown))}")

    declared = {placeholder.name for placeholder in expression.find_all(exp.Placeholder)}
    supplied = set(parameters)
    if declared != supplied:
        raise SqlPolicyError("declared SQL parameters must exactly match supplied parameters")
    return expression.sql(dialect="sqlite")
