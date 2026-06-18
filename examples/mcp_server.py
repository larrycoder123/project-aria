"""A tiny example MCP server for ARIA: a read-only demo and Phase E starter template.

It speaks the Model Context Protocol over stdio and exposes two pure, read-only
tools that ARIA does not have built in. The headline one is a precise calculator:
LLMs are unreliable at exact arithmetic, so this shows ARIA discovering an external
tool at startup and delegating the math to it. Point ARIA at it from `.aria.toml`:

    mcp_server_command = "python"
    mcp_server_args = ["examples/mcp_server.py"]

Then, on the terminal channel, ask ARIA to "calculate 1234 * 5678" or "count the
words in this sentence" and it will call `mcp_calculate` / `mcp_word_count`. Write
your own server the same way to add weather, home automation, or a company API.
"""

import ast

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("aria-example")


def _eval(node: ast.expr) -> float:
    """Evaluate an arithmetic AST node.

    Only numbers and + - * / % ** (and unary +/-) are allowed, so unlike eval()
    this can never run names, calls, or attribute access.
    """
    match node:
        case ast.Constant(value=int() | float() as value):
            return float(value)
        case ast.BinOp(left=left, op=op, right=right):
            lhs, rhs = _eval(left), _eval(right)
            match op:
                case ast.Add():
                    return lhs + rhs
                case ast.Sub():
                    return lhs - rhs
                case ast.Mult():
                    return lhs * rhs
                case ast.Div():
                    return lhs / rhs
                case ast.Mod():
                    return lhs % rhs
                case ast.Pow():
                    return float(lhs**rhs)
        case ast.UnaryOp(op=ast.UAdd(), operand=operand):
            return +_eval(operand)
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            return -_eval(operand)
    raise ValueError("only numbers and + - * / % ** are supported")


@mcp.tool()
def calculate(expression: str) -> str:
    """Evaluate a basic arithmetic expression, e.g. '1234 * 5678' or '240 * 0.15 + 30'."""
    result = _eval(ast.parse(expression, mode="eval").body)
    # Show whole results as integers ("7006652", not "7006652.0").
    return str(int(result)) if result.is_integer() else str(result)


@mcp.tool()
def word_count(text: str) -> int:
    """Count the whitespace-separated words in a string."""
    return len(text.split())


if __name__ == "__main__":
    mcp.run()
