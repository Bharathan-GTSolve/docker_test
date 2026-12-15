import ast
import re
from decimal import Decimal, localcontext


def calculate(expression):
    if not isinstance(expression, str) or len(expression) > 150:
        raise ValueError('Invalid expression')
    expression = expression.replace('×', '*').replace('÷', '/').replace('−', '-').strip()
    if not expression or not re.fullmatch(r'[0-9. +*/()\-]+', expression):
        raise ValueError('Invalid expression')
    try:
        tree = ast.parse(expression, mode='eval')
    except SyntaxError as exc:
        raise ValueError('Invalid expression') from exc
    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Decimal(ast.get_source_segment(expression, node))
        if isinstance(node, ast.UnaryOp):
            value = visit(node.operand)
            if isinstance(node.op, ast.UAdd): return value
            if isinstance(node.op, ast.USub): return -value
        if isinstance(node, ast.BinOp):
            a, b = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add): return a + b
            if isinstance(node.op, ast.Sub): return a - b
            if isinstance(node.op, ast.Mult): return a * b
            if isinstance(node.op, ast.Div): return a / b
        raise ValueError('Unsupported operation')
    with localcontext() as ctx:
        ctx.prec = 28
        result = visit(tree.body)
        if not result.is_finite() or (result and abs(result.adjusted()) > 150):
            raise ValueError('Result out of range')
        s = format(result, 'f')
        return (s.rstrip('0').rstrip('.') if '.' in s else s) if result else '0'
