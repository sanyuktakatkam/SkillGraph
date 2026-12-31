import ast


def analyze_python_code(source_code):

    try:
        tree = ast.parse(source_code)

        imports = set()
        functions = []
        classes = []

        for node in ast.walk(tree):

            if isinstance(node, ast.Import):
                for name in node.names:
                    imports.add(name.name.split(".")[0])

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.add(node.module.split(".")[0])

            elif isinstance(node, ast.FunctionDef):
                functions.append(node.name)

            elif isinstance(node, ast.ClassDef):
                classes.append(node.name)

        return {
            "imports": sorted(imports),
            "functions": sorted(set(functions)),
            "classes": sorted(set(classes)),
            "status": "success"
        }

    except SyntaxError:
        return {
            "status": "error",
            "message": "Invalid Python syntax."
        }
