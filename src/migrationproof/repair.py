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

def propose(sql, *, source_engine="sqlite", target_engine="duckdb", tables=()):
    tree = validate(sql, source_engine, tables)
    # Current SQLGlot already has fixes for the two historical function cases.
    if tree.find(exp.Greatest, exp.Least, exp.Max, exp.Min):
        return tree.sql(dialect=target_engine)
    if source_engine != "sqlite" or target_engine != "duckdb":
        return None
    schema = {name: kind for table in tables for name, kind in table.columns}
    ambiguous = {name for name in schema
                 if sum(name == col for table in tables for col, _ in table.columns) > 1}
    def kind(node):
        if isinstance(node, exp.Column):
            if node.name in ambiguous:
                return "unknown"
            return {"INTEGER": "int", "DOUBLE": "real"}.get(schema.get(node.name), "unknown")
        return _kind(node)
    divisions = list(tree.find_all(exp.Div))
    if not divisions or len(divisions) > 8:
        return None
    for division in divisions:
        kinds = (kind(division.this), kind(division.expression))
        if "unknown" in kinds:
            return None
        denominator = exp.Nullif(this=division.expression.copy(), expression=exp.Literal.number(0))
        cls = exp.Div if "real" in kinds else exp.IntDiv
        division.replace(cls(this=division.this.copy(), expression=denominator))
    return tree.sql(dialect="duckdb")
