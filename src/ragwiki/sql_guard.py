from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Mapping

_FORBIDDEN = re.compile(
    r"\b(?:insert|update|delete|drop|alter|create|grant|revoke|truncate|call|exec|load|outfile)\b",
    re.IGNORECASE,
)
_TABLE_REFERENCE = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][\w.]*)", re.IGNORECASE)
_NAMED_PARAMETER = re.compile(r":([a-zA-Z_][\w]*)")


class SqlPolicyError(ValueError):
    """A candidate query violated the read-only query contract."""


@dataclass(frozen=True)
class QueryPolicy:
    allowed_tables: frozenset[str]


def validate_readonly_sql(
    sql: str, parameters: Mapping[str, object], policy: QueryPolicy
) -> str:
    """Validate a deliberately small SQL subset before a read-only adapter runs it.

    This demo intentionally fails closed. A production service should additionally
    parse SQL with an AST parser and run under a database account with read-only,
    least-privilege permissions.
    """
    statement = sql.strip()
    if not statement:
        raise SqlPolicyError("empty SQL is not allowed")
    if ";" in statement.rstrip(";"):
        raise SqlPolicyError("only one SQL statement is allowed")
    statement = statement.rstrip(";").strip()
    if not re.match(r"^(select|with)\b", statement, re.IGNORECASE):
        raise SqlPolicyError("only SELECT or WITH queries are allowed")
    if "--" in statement or "/*" in statement or "*/" in statement:
        raise SqlPolicyError("SQL comments are not allowed")
    if _FORBIDDEN.search(statement):
        raise SqlPolicyError("query contains a forbidden keyword")

    referenced = {match.group(1).split(".")[-1].lower() for match in _TABLE_REFERENCE.finditer(statement)}
    if not referenced:
        raise SqlPolicyError("query must reference an allowed table")
    unknown = referenced - {table.lower() for table in policy.allowed_tables}
    if unknown:
        raise SqlPolicyError(f"table is outside the allow-list: {', '.join(sorted(unknown))}")

    declared = set(_NAMED_PARAMETER.findall(statement))
    supplied = set(parameters)
    if declared != supplied:
        raise SqlPolicyError("declared SQL parameters must exactly match supplied parameters")
    return statement
