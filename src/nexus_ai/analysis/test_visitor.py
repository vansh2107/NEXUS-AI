"""AST visitor for analyzing test files."""

import ast
from pathlib import Path

from nexus_ai.analysis.models import (
    AssertionInfo,
    AssertionType,
    FindingConfidence,
    Position,
    TestFile,
    TestFunction,
    TestType,
)


class TestFileVisitor(ast.NodeVisitor):
    """AST visitor to extract test information from a test file."""

    def __init__(self, file_path: Path, project_root: Path):
        self.file_path = file_path
        self.project_root = project_root
        self.relative_path = file_path.relative_to(project_root)
        self.test_file = TestFile(
            path=file_path,
            relative_path=self.relative_path,
        )
        self.current_class: str | None = None
        self.imports: list[str] = []
        self._function_stack: list[TestFunction] = []

    def visit(self, node: ast.AST) -> None:
        """Visit node with error handling."""
        try:
            super().visit(node)
        except Exception:
            # Gracefully handle any AST visiting errors
            pass

    def visit_Module(self, node: ast.Module) -> None:
        """Visit module node."""
        self.test_file.module_docstring = ast.get_docstring(node)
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

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Visit class definition."""
        # Check if this is a test class
        is_test_class = self._is_test_class(node)
        old_class = self.current_class

        if is_test_class:
            self.current_class = node.name
            self.test_file.classes.append(node.name)

        self.generic_visit(node)
        self.current_class = old_class

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Visit function definition."""
        # Check if this is a test function
        is_test = self._is_test_function(node)
        is_fixture = self._is_fixture(node)

        if is_test or is_fixture or self.current_class:
            test_func = self._create_test_function(node, is_test, is_fixture)
            if test_func:
                if is_fixture:
                    self.test_file.fixtures.append(test_func.name)
                else:
                    self.test_file.functions.append(test_func)

        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Visit async function definition."""
        self.visit_FunctionDef(node)  # type: ignore[arg-type]

    def _is_test_class(self, node: ast.ClassDef) -> bool:
        """Check if class is a test class."""
        # unittest TestCase subclasses
        for base in node.bases:
            if isinstance(base, ast.Name) and "TestCase" in base.id:
                return True
            if isinstance(base, ast.Attribute):
                if base.attr == "TestCase":
                    return True
        # pytest-style: class name starts with Test
        return node.name.startswith("Test")

    def _is_test_function(self, node: ast.FunctionDef) -> bool:
        """Check if function is a test function."""
        # Name starts with test_
        if node.name.startswith("test_"):
            return True
        # Has pytest.mark decorator
        for decorator in node.decorator_list:
            if self._is_pytest_mark(decorator):
                return True
        return False

    def _is_fixture(self, node: ast.FunctionDef) -> bool:
        """Check if function is a pytest fixture."""
        for decorator in node.decorator_list:
            # Check for @fixture
            if isinstance(decorator, ast.Name) and decorator.id == "fixture":
                return True
            # Check for @pytest.fixture
            if isinstance(decorator, ast.Attribute) and decorator.attr == "fixture":
                return True
            # Check for @fixture(...)
            if isinstance(decorator, ast.Call):
                if isinstance(decorator.func, ast.Name) and decorator.func.id == "fixture":
                    return True
                if isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "fixture":
                    return True
        return False

    def _is_pytest_mark(self, decorator: ast.expr) -> bool:
        """Check if decorator is a ``pytest.mark.*`` marker.

        ``ast.Attribute.attr`` is only the final name of the attribute chain
        (``@pytest.mark.skip`` yields ``attr == "skip"``), so the chain must
        be walked to find a ``mark`` attribute.
        """
        if isinstance(decorator, ast.Call):
            return self._is_pytest_mark(decorator.func)
        if isinstance(decorator, ast.Attribute):
            # Walk the chain: pytest.mark.skip -> Attribute(attr='skip',
            # value=Attribute(attr='mark', value=Name('pytest')))
            current: ast.expr = decorator
            while isinstance(current, ast.Attribute):
                if current.attr == "mark":
                    return True
                current = current.value
            return False
        return False

    def _create_test_function(
        self, node: ast.FunctionDef, is_test: bool, is_fixture: bool
    ) -> TestFunction | None:
        """Create TestFunction from AST node."""
        position = Position(
            line=node.lineno,
            column=node.col_offset,
            end_line=node.end_lineno,
            end_column=node.end_col_offset,
        )

        # Determine test type
        if is_fixture:
            test_type = TestType.FIXTURE
        elif self.current_class:
            test_type = TestType.METHOD
        else:
            test_type = TestType.FUNCTION

        # Extract decorators
        decorators = []
        markers = []
        is_parametrized = False
        parametrize_args = []

        for decorator in node.decorator_list:
            dec_str = self._decorator_to_string(decorator)
            decorators.append(dec_str)

            # Check for parametrize
            if "parametrize" in dec_str:
                is_parametrized = True
                test_type = TestType.PARAMETRIZED
                # Extract parametrize arguments
                if isinstance(decorator, ast.Call):
                    for arg in decorator.args:
                        if isinstance(arg, ast.Constant):
                            parametrize_args.append(str(arg.value))

            # Check for markers
            if "mark." in dec_str:
                marker_name = dec_str.split("mark.")[-1].split("(")[0]
                markers.append(marker_name)
            elif dec_str.lower().startswith("skip"):
                markers.append("skip")
            elif dec_str.lower().startswith("xfail"):
                markers.append("xfail")

        # Extract fixtures used (from function arguments)
        fixtures_used: list[str] = []
        for parameter in node.args.args:
            if parameter.arg in (
                "fixture",
                "request",
                "tmp_path",
                "tmpdir",
                "monkeypatch",
                "capsys",
                "capfd",
            ):
                fixtures_used.append(parameter.arg)

        # Create test function
        test_func = TestFunction(
            name=node.name,
            # The project-relative path is stored rather than the absolute
            # one: ``file_path`` is serialised into reports, and an absolute
            # path would embed the analysing user's directory layout.
            file_path=self.relative_path,
            position=position,
            test_type=test_type,
            parent_class=self.current_class,
            is_parametrized=is_parametrized,
            parametrize_args=parametrize_args,
            decorators=decorators,
            fixtures_used=fixtures_used,
            markers=markers,
            docstring=ast.get_docstring(node),
        )

        # Check for skip/xfail decorators
        for marker in markers:
            if marker == "skip":
                test_func.is_skipped = True
            if marker == "xfail":
                test_func.is_expected_failure = True

        # Visit function body to find assertions and imports
        assertion_visitor = AssertionVisitor(test_func)
        assertion_visitor.visit(node)

        return test_func

    def _decorator_to_string(self, decorator: ast.expr) -> str:
        """Convert decorator AST to string representation."""
        if isinstance(decorator, ast.Name):
            return decorator.id
        elif isinstance(decorator, ast.Attribute):
            return f"{self._decorator_to_string(decorator.value)}.{decorator.attr}"
        elif isinstance(decorator, ast.Call):
            func_str = self._decorator_to_string(decorator.func)
            args = []
            for arg in decorator.args:
                if isinstance(arg, ast.Constant):
                    args.append(repr(arg.value))
                else:
                    args.append("...")
            for kw in decorator.keywords:
                if isinstance(kw.value, ast.Constant):
                    args.append(f"{kw.arg}={kw.value!r}")
                else:
                    args.append(f"{kw.arg}=...")
            return f"{func_str}({', '.join(args)})"
        return "..."

    def finalize(self) -> TestFile:
        """Finalize and return the test file."""
        self.test_file.imports = self.imports
        return self.test_file


class AssertionVisitor(ast.NodeVisitor):
    """AST visitor to find assertions in test functions."""

    def __init__(self, test_function: TestFunction):
        self.test_function = test_function

    def visit_Import(self, node: ast.Import) -> None:
        """Visit import statement inside a test function body."""
        for alias in node.names:
            self.test_function.imports.append(alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """Visit from-import statement inside a test function body."""
        module = node.module or ""
        for alias in node.names:
            self.test_function.imports.append(f"{module}.{alias.name}")
        self.generic_visit(node)

    def visit_Assert(self, node: ast.Assert) -> None:
        """Visit assert statement."""
        assertion = self._analyze_assert(node)
        if assertion:
            self.test_function.assertions.append(assertion)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        """Visit function calls to find assertion-like calls."""
        # Check for pytest.raises, assertRaises, etc.
        assertion = self._analyze_call(node)
        if assertion:
            self.test_function.assertions.append(assertion)
        self.generic_visit(node)

    def _analyze_assert(self, node: ast.Assert) -> AssertionInfo | None:
        """Analyze an assert statement."""
        if node.test is None:
            return None

        code_snippet = ast.unparse(node) if hasattr(ast, "unparse") else "<unparseable>"
        position = Position(
            line=node.lineno,
            column=node.col_offset,
            end_line=node.end_lineno,
            end_column=node.end_col_offset,
        )

        # Determine assertion type
        assertion_type = self._classify_assertion(node.test)

        return AssertionInfo(
            assertion_type=assertion_type,
            position=position,
            code_snippet=code_snippet[:200],
            description=self._describe_assertion(node.test, assertion_type),
            confidence=self._assertion_confidence(assertion_type),
        )

    def _analyze_call(self, node: ast.Call) -> AssertionInfo | None:
        """Analyze a function call for assertion patterns."""
        # Check for pytest.raises, unittest.assertRaises, etc.
        func_name = self._get_call_name(node)
        if not func_name:
            return None

        assertion_types = {
            "pytest.raises": AssertionType.EXCEPTION,
            "raises": AssertionType.EXCEPTION,
            "assertRaises": AssertionType.EXCEPTION,
            "assertRaisesRegex": AssertionType.EXCEPTION,
            "assertAlmostEqual": AssertionType.EQUALITY,
            "assertNotAlmostEqual": AssertionType.INEQUALITY,
            "assertGreater": AssertionType.INEQUALITY,
            "assertLess": AssertionType.INEQUALITY,
            "assertGreaterEqual": AssertionType.INEQUALITY,
            "assertLessEqual": AssertionType.INEQUALITY,
            "assertEqual": AssertionType.EQUALITY,
            "assertNotEqual": AssertionType.INEQUALITY,
            "assertTrue": AssertionType.BOOLEAN,
            "assertFalse": AssertionType.BOOLEAN,
            "assertIs": AssertionType.EQUALITY,
            "assertIsNot": AssertionType.INEQUALITY,
            "assertIsNone": AssertionType.EQUALITY,
            "assertIsNotNone": AssertionType.INEQUALITY,
            "assertIn": AssertionType.MEMBERSHIP,
            "assertNotIn": AssertionType.MEMBERSHIP,
            "assertIsInstance": AssertionType.TYPE,
            "assertNotIsInstance": AssertionType.TYPE,
            "assertRegex": AssertionType.SNAPSHOT,
            "assertNotRegex": AssertionType.SNAPSHOT,
        }

        if func_name in assertion_types:
            code_snippet = ast.unparse(node) if hasattr(ast, "unparse") else "<unparseable>"
            position = Position(
                line=node.lineno,
                column=node.col_offset,
                end_line=node.end_lineno,
                end_column=node.end_col_offset,
            )

            return AssertionInfo(
                assertion_type=assertion_types[func_name],
                position=position,
                code_snippet=code_snippet[:200],
                description=f"Assertion call: {func_name}",
                confidence=FindingConfidence.HIGH,
            )

        return None

    def _get_call_name(self, node: ast.Call) -> str | None:
        """Get the full name of a function call."""
        if isinstance(node.func, ast.Name):
            return node.func.id
        elif isinstance(node.func, ast.Attribute):
            base = (
                self._get_call_name(node.func.value)
                if isinstance(node.func.value, ast.Call)
                else None
            )
            if base:
                return f"{base}.{node.func.attr}"
            # For module.function pattern
            if isinstance(node.func.value, ast.Name):
                return f"{node.func.value.id}.{node.func.attr}"
            return node.func.attr
        return None

    def _classify_assertion(self, test: ast.expr) -> AssertionType:
        """Classify the type of assertion."""
        if isinstance(test, ast.Compare):
            ops = test.ops
            if len(ops) == 1:
                op = ops[0]
                if isinstance(op, ast.Eq):
                    return AssertionType.EQUALITY
                elif isinstance(op, ast.NotEq):
                    return AssertionType.INEQUALITY
                elif isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                    return AssertionType.INEQUALITY
                elif isinstance(op, (ast.In, ast.NotIn)):
                    return AssertionType.MEMBERSHIP
                elif isinstance(op, (ast.Is, ast.IsNot)):
                    return AssertionType.EQUALITY
        elif isinstance(test, ast.Call):
            # Check for isinstance, issubclass calls
            func_name = self._get_call_name(test)
            if func_name in ("isinstance", "issubclass"):
                return AssertionType.TYPE
        elif isinstance(test, ast.UnaryOp):
            if isinstance(test.op, ast.Not):
                return AssertionType.BOOLEAN
        elif isinstance(test, ast.Name):
            # Simple boolean variable
            return AssertionType.BOOLEAN
        elif isinstance(test, ast.Constant):
            # assert True/False
            return AssertionType.BOOLEAN

        return AssertionType.UNKNOWN

    def _describe_assertion(self, test: ast.expr, assertion_type: AssertionType) -> str:
        """Generate human-readable description of assertion."""
        descriptions = {
            AssertionType.EQUALITY: "Equality assertion",
            AssertionType.INEQUALITY: "Inequality/comparison assertion",
            AssertionType.BOOLEAN: "Boolean assertion",
            AssertionType.EXCEPTION: "Exception assertion",
            AssertionType.TYPE: "Type assertion",
            AssertionType.MEMBERSHIP: "Membership assertion",
            AssertionType.SNAPSHOT: "Snapshot/regex assertion",
            AssertionType.NONE: "No assertion",
            AssertionType.UNKNOWN: "Unknown assertion pattern",
        }
        return descriptions.get(assertion_type, "Unknown assertion")

    def _assertion_confidence(self, assertion_type: AssertionType) -> FindingConfidence:
        """Get confidence level for assertion classification."""
        if assertion_type in (
            AssertionType.EQUALITY,
            AssertionType.INEQUALITY,
            AssertionType.EXCEPTION,
        ):
            return FindingConfidence.HIGH
        elif assertion_type in (
            AssertionType.BOOLEAN,
            AssertionType.MEMBERSHIP,
            AssertionType.TYPE,
        ):
            return FindingConfidence.MEDIUM
        return FindingConfidence.LOW
