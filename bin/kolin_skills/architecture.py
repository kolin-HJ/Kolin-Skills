import ast
import graphlib


def dependencies(node):
    if isinstance(node, ast.Import):
        return [item.name.split(".")[1] for item in node.names if item.name.startswith("kolin_skills.")]
    if not isinstance(node, ast.ImportFrom):
        return []
    if node.module == "kolin_skills" or (node.level == 1 and not node.module):
        return [item.name for item in node.names]
    if node.level == 1:
        return [node.module.split(".")[0]]
    if node.module and node.module.startswith("kolin_skills."):
        return [node.module.split(".")[1]]
    return []


def architecture_problems(root):
    modules = {p.stem: p for p in sorted((root / "bin/kolin_skills").glob("*.py"))}
    owners = {}
    graph = graphlib.TopologicalSorter()
    problems = []
    for name, path in modules.items():
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            for dep in dependencies(node):
                if dep not in modules:
                    continue
                graph.add(name, dep)
                if name in {"helpers", "evidence"} or dep == "cli":
                    problems.append(f"{path.name}:{node.lineno} move {dep} wiring into cli.py and keep shared modules independent")
        for fn in tree.body:
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                location = f"{path.name}:{fn.lineno}"
                previous = owners.setdefault(ast.dump(fn), location)
                if previous != location:
                    problems.append(f"{location} duplicates {fn.name} at {previous}. Keep one implementation.")
    try:
        graph.prepare()
    except graphlib.CycleError as error:
        problems.append("break import cycle " + " -> ".join(error.args[1]))
    return problems
