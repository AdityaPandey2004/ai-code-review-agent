
import tree_sitter_python as tspython
from tree_sitter import Language, Parser


PYTHON_LANGUAGE = Language(tspython.language())


def extract_functions(source_code: str):
    parser = Parser(PYTHON_LANGUAGE)

    tree = parser.parse(source_code.encode("utf-8"))

    functions = []

    def walk(node):
        if node.type == "function_definition":
            name_node = node.child_by_field_name("name")

            functions.append({
                "name": name_node.text.decode("utf-8"),
                "start_line": node.start_point.row + 1,
                "end_line": node.end_point.row + 1,
                "code": node.text.decode("utf-8"),
            })

        for child in node.children:
            walk(child)

    walk(tree.root_node)

    return functions
