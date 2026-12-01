"""Fail-closed arithmetic SELECT subset."""
import sqlglot
from sqlglot import exp

def validate(sql, dialect):
    if len(sql) > 8192:
        raise ValueError("SQL budget exceeded")
    statements = sqlglot.parse(sql, read=dialect)
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        raise ValueError("Only one SELECT is allowed")
    tree = statements[0]
    allowed = (exp.Select, exp.Alias, exp.Identifier, exp.Literal, exp.Null,
               exp.Neg, exp.Paren, exp.Div, exp.IntDiv, exp.Nullif,
               exp.Add, exp.Sub, exp.Mul)
    nodes = list(tree.walk())
    if len(nodes) > 256 or any(not isinstance(n, allowed) for n in nodes):
        raise ValueError("SQL is outside the approved scalar arithmetic subset")
    return tree
