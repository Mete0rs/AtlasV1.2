import ast
import logging
from config import LOG_FILE

# 1. THE WHITELIST: Only these are allowed. 
# Atlas can NEVER use something not on this list.
ALLOWED_MODULES = {'math', 'time', 'json', 'datetime', 'pathlib'}
ALLOWED_FUNCTIONS = {'print', 'len', 'range', 'dict', 'list', 'set', 'int', 'str', 'float'}

def check_ast_safety(code_string: str) -> dict:
    """
    Physical Interceptor: Whitelist-based security.
    If it's not explicitly allowed, it's banned.
    """
    try:
        tree = ast.parse(code_string)
    except SyntaxError as e:
        return {"is_safe": False, "violations": [f"Syntax Error: {e}"]}

    violations = []
    
    for node in ast.walk(tree):
        # Check Imports
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name not in ALLOWED_MODULES:
                    violations.append(f"Illegal Module Access: '{alias.name}'")

        # Check Function Calls
        if isinstance(node, ast.Call):
            func_name = ""
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                func_name = node.func.attr
            
            # If the function is not in our whitelist and not a method on a local object
            if func_name and func_name not in ALLOWED_FUNCTIONS:
                # We allow basic methods like .append or .write to keep it functional
                if func_name not in ['append', 'extend', 'write', 'read', 'close', 'mkdir']:
                    violations.append(f"Illegal Function Call: '{func_name}'")

    is_safe = len(violations) == 0
    
    if not is_safe:
        with open(LOG_FILE, "a") as f:
            f.write(f"[SECURITY ALERT] Atlas attempted banned actions: {violations}\n")

    return {"is_safe": is_safe, "violations": violations}