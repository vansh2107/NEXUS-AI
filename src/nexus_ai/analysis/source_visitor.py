"""AST visitor for analyzing source files."""

import ast
from pathlib import Path

from nexus_ai.analysis.models import (
    SourceFile,
)


class SourceFileVisitor(ast.NodeVisitor):
    """AST visitor to extract source code information."""

    def __init__(self, file_path: Path, project_root: Path):
        self.file_path = file_path
        self.project_root = project_root
        self.relative_path = file_path.relative_to(project_root)
        self.module_name = self._compute_module_name()
        self.source_file = SourceFile(
            path=file_path,
            relative_path=self.relative_path,
            module_name=self.module_name,
        )
        self.imports: list[str] = []

    def _compute_module_name(self) -> str:
        """Compute Python module name from file path."""
        rel = self.relative_path
        # Remove .py extension
        if rel.suffix == ".py":
            rel = rel.with_suffix("")
        # Convert path separators to dots
        module_name = ".".join(rel.parts)
        # Handle src-layout: remove 'src' prefix if present
        if module_name.startswith("src."):
            module_name = module_name[4:]
        # Handle __init__.py: module name is the package, not package.__init__
        if module_name.endswith(".__init__"):
            module_name = module_name[:-9]  # Remove ".__init__"
        return module_name

    def visit(self, node: ast.AST) -> None:
        """Visit node with error handling."""
        try:
            super().visit(node)
        except Exception:
            pass

    def visit_Module(self, node: ast.Module) -> None:
        """Visit module node."""
        self.source_file.module_docstring = ast.get_docstring(node)
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        """Visit import statement."""
        for alias in node.names:
            self.imports.append(alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """Visit from import statement."""
        module = node.module or ""
        for alias in node.names:
            self.imports.append(f"{module}.{alias.name}")
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Visit function definition."""
        self.source_file.functions.append(node.name)
        # Check for raise statements in function body
        self._check_raises(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Visit async function definition."""
        self.visit_FunctionDef(node)  # type: ignore[arg-type]

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Visit class definition."""
        self.source_file.classes.append(node.name)
        self.generic_visit(node)

    def visit_Raise(self, node: ast.Raise) -> None:
        """Visit raise statement."""
        if node.exc:
            exc_name = self._get_exception_name(node.exc)
            if exc_name and exc_name not in self.source_file.raises_exceptions:
                self.source_file.raises_exceptions.append(exc_name)
        self.generic_visit(node)

    def _check_raises(self, node: ast.FunctionDef) -> None:
        """Check for raise statements raised directly by this function.

        Nested functions and lambdas are skipped: a raise inside them belongs
        to that inner scope, not to the enclosing function. ``visit_Raise``
        already records every raise in the module exactly once.
        """
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            for sub in ast.walk(child):
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    continue
                if isinstance(sub, ast.Raise) and sub.exc:
                    exc_name = self._get_exception_name(sub.exc)
                    if exc_name and exc_name not in self.source_file.raises_exceptions:
                        self.source_file.raises_exceptions.append(exc_name)

    def _get_exception_name(self, node: ast.expr) -> str | None:
        """Get exception name from a raise target.

        Handles both ``raise ValueError(...)`` (a Call) and ``raise ValueError``
        (a bare Name), plus attribute access such as ``raise errors.Custom``.
        """
        if isinstance(node, ast.Call):
            node = node.func
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return node.attr
        return None

    def finalize(self) -> SourceFile:
        """Finalize and return the source file."""
        self.source_file.imports = self.imports
        return self.source_file
