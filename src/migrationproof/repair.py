"""One bounded AST repair, restricted to proven literal operand types."""
from sqlglot import exp
from .safety import validate

def _kind(node):
    if isinstance(node, (exp.Neg, exp.Paren)):
        return _kind(node.this)
    if isinstance(node, exp.Null):
        return "null"
    if isinstance(node, exp.Literal) and not node.is_string:
        return "int" if node.is_int else "real"
    return "unknown"

def propose(sql):
    tree = validate(sql, "sqlite")
    divisions = list(tree.find_all(exp.Div))
    if not divisions or len(divisions) > 8:
        return None
    for division in divisions:
        kinds = (_kind(division.this), _kind(division.expression))
        if "unknown" in kinds:
            return None
        denominator = exp.Nullif(this=division.expression.copy(), expression=exp.Literal.number(0))
        cls = exp.Div if "real" in kinds else exp.IntDiv
        division.replace(cls(this=division.this.copy(), expression=denominator))
    return tree.sql(dialect="duckdb")
