"""Tree-sitter declarations and bounded Go lexical call resolution."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from importlib.metadata import PackageNotFoundError, version
from pathlib import PurePosixPath
import re

from kge_v5.sources.registry import RegistryError
from kge_v5.local_go import build_profile


DEPENDENCIES = {"tree-sitter": "0.25.2", "tree-sitter-go": "0.25.0", "jsonschema": "4.26.0"}
_PLATFORMS = frozenset(
    "aix android darwin dragonfly freebsd hurd illumos ios js linux netbsd openbsd plan9 solaris wasip1 windows "
    "386 amd64 amd64p32 arm arm64 loong64 mips mipsle mips64 mips64le ppc64 ppc64le riscv64 s390x sparc64 wasm".split()
)
_BUILD = re.compile(rb"(?m)^[ \t]*//[ \t]*(?:go:build|\+build)\b")
_LINKNAME = re.compile(rb"(?m)^[ \t]*//go:linkname\b")
_MODULE = re.compile(rb'(?m)^[ \t]*module[ \t]+(?:"([A-Za-z0-9._/-]+)"|([A-Za-z0-9._/-]+))[ \t]*(?://[^\r\n]*)?\r?$')
_IDENTIFIER = rb"[A-Za-z_][A-Za-z_0-9]*"
_RECEIVER = re.compile(rb"\(\s*(" + _IDENTIFIER + rb")\s+(\*?)\s*(" + _IDENTIFIER + rb")\s*,?\s*\)")
_SELECTOR = re.compile(rb"(" + _IDENTIFIER + rb")\s*\.\s*(" + _IDENTIFIER + rb")")
_FIELD_SELECTOR = re.compile(_SELECTOR.pattern + rb"\s*\.\s*(" + _IDENTIFIER + rb")")
_FIELD_TYPE = re.compile(rb"\*?\s*(" + _IDENTIFIER + rb")")
_IMPORT = re.compile(rb'"([A-Za-z0-9._/-]+)"')
_RAW_IMPORT = re.compile(rb'`([A-Za-z0-9._/-]+)`')


def parser():
    try:
        if any(version(name) != expected for name, expected in DEPENDENCIES.items()):
            raise RegistryError("GO_GRAPH_DEPENDENCY_VERSION")
        from tree_sitter import Language, Parser
        import tree_sitter_go
    except (ImportError, PackageNotFoundError):
        raise RegistryError("GO_GRAPH_DEPENDENCIES_REQUIRED") from None
    grammar = Language(tree_sitter_go.language())
    if grammar.abi_version != 15:
        raise RegistryError("GO_GRAPH_DEPENDENCY_VERSION")
    return Parser(grammar)


def _directory(path):
    return str(PurePosixPath(path).parent)


def _token(data, node):
    return data[node.start_byte:node.end_byte]


def _walk(node, *, stop=()):
    pending = [node]
    while pending:
        current = pending.pop()
        yield current
        if current.type not in stop:
            pending.extend(reversed(current.named_children))


def _names(data, node):
    return {_token(data, item) for item in _walk(node)
            if item.type in ("identifier", "type_identifier")}


def _local_bindings(data, declaration, body):
    # Withhold the whole function for a possibly shadowing name. This avoids
    # claiming a binding across branch scopes, short declarations or closures.
    bindings = set()
    for key in ("parameters", "result", "type_parameters"):
        part = declaration.child_by_field_name(key)
        if part is not None:
            for parameter in part.named_children:
                bindings.update(_token(data, name) for name in parameter.children_by_field_name("name"))
    for node in _walk(body, stop=("func_literal",)):
        if node.type in ("short_var_declaration", "range_clause", "receive_statement", "type_switch_statement"):
            key = {"type_switch_statement": "alias"}.get(node.type, "left")
            if (left := node.child_by_field_name(key)) is not None:
                bindings.update(_names(data, left))
        elif node.type in ("var_spec", "const_spec", "type_spec", "type_alias"):
            bindings.update(_token(data, name) for name in node.children_by_field_name("name"))
    return bindings


def _span(node):
    return node.start_point.row + 1, node.end_point.row + bool(node.end_point.column)


@dataclass
class Definition:
    path: str
    package: tuple
    name: str
    receiver: str
    receiver_name: bytes
    pointer: bool
    node: object
    body: object

    @property
    def key(self):
        return (*self.package, self.receiver, self.name)

    @property
    def display(self):
        if not self.receiver:
            return self.name
        return f"({'*' if self.pointer else ''}{self.receiver}).{self.name}"


def _module_name(data):
    matches = _MODULE.findall(data)
    return next(filter(None, matches[0])).decode("ascii") if len(matches) == 1 else None


def _receiver_base(data, node):
    receiver = node.child_by_field_name("receiver")
    binding = receiver.named_children[0] if len(receiver.named_children) == 1 else None
    base = binding.child_by_field_name("type") if binding is not None else None
    if base is not None and base.type == "pointer_type":
        base = base.named_children[0]
    if base is not None and base.type == "generic_type":
        base = base.child_by_field_name("type")
    return _token(data, base).decode() if base is not None and base.type == "type_identifier" else None


def _package_specs(node):
    types = ("var_spec", "const_spec", "type_spec", "type_alias")
    return (spec for spec in _walk(node, stop=types) if spec.type in types)


def _variant_names(root, data, package):
    """Inventory possible namespace effects without admitting variant bodies."""
    keys = set()
    for node in root.named_children:
        if node.type in ("const_declaration", "var_declaration", "type_declaration"):
            keys.update((*package, "", _token(data, label).decode())
                        for spec in _package_specs(node) for label in spec.children_by_field_name("name"))
        elif node.type in ("function_declaration", "method_declaration"):
            receiver = _receiver_base(data, node) if node.type == "method_declaration" else ""
            if receiver is None:
                return None
            keys.add((*package, receiver, _token(data, node.child_by_field_name("name")).decode()))
        elif node.type not in ("package_clause", "import_declaration", "comment"):
            return None
    return keys


def _struct_fields(structure, data):
    """Index explicit fields. Implicit fields can compete but cannot prove a call."""
    fields = defaultdict(list)
    for field in structure.named_children[0].named_children:
        if field.type != "field_declaration":
            continue
        field_type = field.child_by_field_name("type")
        labels = field.children_by_field_name("name")
        if not labels:
            # Embedded declarations have an implicit name, including qualified
            # and instantiated types. Hold this struct for field proof.
            return {}
        exact = _FIELD_TYPE.fullmatch(_token(data, field_type))
        for label in labels:
            fields[_token(data, label)].append((exact[1].decode(), _span(field)) if exact else None)
    return fields


def _receiver_effect_nodes(data, caller, fields):
    """Locate direct writes, bare escapes, address use and opaque receiver calls."""
    receiver = caller.receiver_name
    for node in _walk(caller.body):
        if node.type in ("assignment_statement", "short_var_declaration", "range_clause", "receive_statement"):
            left = node.child_by_field_name("left")
            if left is not None and receiver in _names(data, left):
                yield node
                continue
        if node.type == "unary_expression" and _token(data, node).startswith(b"&") and receiver in _names(data, node):
            yield node
            continue
        if node.type != "identifier" or _token(data, node) != receiver:
            continue
        selector = node.parent
        if selector.type != "selector_expression" or selector.child_by_field_name("operand") != node:
            yield node
            continue
        if _token(data, selector.child_by_field_name("field")) not in fields:
            yield selector
            continue
        use = selector.parent
        if use.type == "call_expression" and use.child_by_field_name("function") == selector:
            yield use


def _statements(block):
    items = next((item for item in block.named_children if item.type == "statement_list"), None)
    return [item for item in items.named_children if item.type != "comment"] if items is not None else []


def _branch_returns(block):
    statements = _statements(block)
    straight_line = ("assignment_statement", "expression_statement", "short_var_declaration", "var_declaration")
    return (bool(statements) and statements[-1].type == "return_statement"
            and all(item.type in straight_line for item in statements[:-1])
            and all(item.type != "func_literal" for item in _walk(block)))


def _receiver_effects(data, caller, fields):
    effects = list(_receiver_effect_nodes(data, caller, fields))
    if not effects:
        return ()
    # A return can exclude an effect only in a simple arm of an earlier
    # top-level sibling. The existing guard still handles uncertain flow.
    exits = {}
    uncertain = ("for_statement", "goto_statement", "labeled_statement")
    if all(item.type not in uncertain for item in _walk(caller.body)):
        for statement in _statements(caller.body):
            if statement.type != "if_statement":
                continue
            otherwise = statement.child_by_field_name("alternative")
            if otherwise is not None and otherwise.type != "block":
                continue
            branches = (statement.child_by_field_name("consequence"), otherwise)
            returning = [branch for branch in branches if branch is not None and _branch_returns(branch)]
            if len(returning) == 1:
                exits[returning[0].start_byte] = statement.end_byte

    def exit_before(effect):
        parent = effect
        while parent != caller.body:
            if parent.type == "block" and parent.start_byte in exits:
                return exits[parent.start_byte]
            parent = parent.parent
        return None

    return tuple((effect.start_byte, exit_before(effect)) for effect in effects)


def analyze(go, manifests, skipped, go_parser, *, profile=build_profile.Profile(), audit=None):
    audit = {} if audit is None else audit
    if not profile.tests:
        return _analyze(go, manifests, skipped, go_parser, profile, audit)

    # Test package variants may see ordinary declarations in their own
    # namespace. Ordinary results are always established without tests.
    normal_audit, tested_audit = {}, {}
    ordinary = _analyze(go, manifests, skipped, go_parser, replace(profile, tests=False), normal_audit)
    tested = _analyze(go, manifests, skipped, go_parser, profile, tested_audit)
    files, definitions, calls, paths, counts, _, module, witnesses = ordinary
    test_definitions = {key: item for key, item in tested[1].items()
                        if item.path.endswith("_test.go") and key not in definitions}
    definitions.update(test_definitions)
    for path, disposition in tested[3].items():
        if path.endswith("_test.go"):
            paths[path] = disposition
            if path in tested[0]:
                files[path] = tested[0][path]
    test_calls = [call for call in tested[2] if call[0] in test_definitions and call[1] in definitions]
    calls.extend(test_calls)
    witnesses.update({(left, right, span): tested[7][left, right, span] for left, right, span, _ in test_calls
                      if (left, right, span) in tested[7]})
    audit.update(normal_audit)
    audit.update((path, info) for path, info in tested_audit.items() if path.endswith("_test.go"))
    totals = Counter()
    for row in audit.values():
        totals.update(row.get("callOutcomes", {}))
    counts.clear()
    for row in audit.values():
        counts.update(row.get("definitionOutcomes", {}))
    return files, definitions, calls, paths, counts, totals, module, witnesses


def _analyze(go, manifests, skipped, go_parser, profile, audit):
    files, scopes, imports, definitions = {}, defaultdict(set), {}, []
    names, structs, blocked = Counter(), Counter(), set()
    test_scopes, test_blocked, packages = defaultdict(set), set(), {}
    variant_names, variant_scopes = set(), defaultdict(set)
    structures = {}
    definition_counts = Counter()
    modules = {_directory(path): _module_name(data) for path, data in manifests.items()}
    modules.update({_directory(path): None for path in skipped if path.endswith("/go.mod") or path == "go.mod"})
    dispositions = dict(skipped)
    blocked.update(_directory(path) for path, reason in skipped.items()
                   if path.endswith(".go") and not path.endswith("_test.go") and reason != "excluded_path")
    test_blocked.update(_directory(path) for path, reason in skipped.items()
                        if path.endswith("_test.go") and reason != "excluded_path")

    for path, data in sorted(go.items()):
        filename = PurePosixPath(path).stem
        is_test = filename.endswith("_test")
        if is_test and not profile.tests:
            dispositions[path] = "test_file"
            continue
        folder = _directory(path)
        invalid = test_blocked if is_test else blocked
        constraint_stem = filename.removesuffix("_test")
        conditional = ("_" in constraint_stem and constraint_stem.rsplit("_", 1)[-1] in _PLATFORMS) or bool(_BUILD.search(data))
        stage = audit.setdefault(path, {"conditional": conditional})
        if profile.target and not profile.filename(path):
            dispositions[path] = "build_profile_excluded"
            continue
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            dispositions[path] = "unsupported_encoding"
            invalid.add(folder)
            continue
        root = go_parser.parse(data).root_node
        clause = next((node for node in root.named_children if node.type == "package_clause"), None)
        if root.has_error or clause is None:
            dispositions[path] = "parse_error"
            invalid.add(folder)
            continue
        stage["parsed"] = True
        if profile.target and conditional:
            try:
                active = build_profile.header(profile, data, root, clause)
            except ValueError:
                dispositions[path] = "unsupported_build_constraint"
                invalid.add(folder)
                continue
            if not active:
                dispositions[path] = "build_profile_excluded"
                continue
        specs = [item for node in root.named_children if node.type == "import_declaration"
                 for item in _walk(node) if item.type == "import_spec"]
        imports_raw = [_token(data, item.child_by_field_name("path")) for item in specs]
        if any(path in (b'"C"', b'`C`') for path in imports_raw):
            dispositions[path] = "build_conditional_cgo"
            invalid.add(folder)
            continue
        if profile.target and any(not (_IMPORT.fullmatch(item) or _RAW_IMPORT.fullmatch(item)) for item in imports_raw):
            dispositions[path] = "unsupported_profile_import_literal"
            invalid.add(folder)
            continue
        package = (folder, _token(data, clause.named_children[0]).decode())
        if conditional and not profile.target:
            keys = _variant_names(root, data, package)
            if (keys is None or _LINKNAME.search(data)
                    or any(not (_IMPORT.fullmatch(path) or _RAW_IMPORT.fullmatch(path)) for path in imports_raw)):
                dispositions[path] = "build_conditional_unenumerated"
                invalid.add(folder)
            else:
                dispositions[path] = "build_conditional_inventoried"
                variant_names.update(keys)
                if not is_test:
                    variant_scopes[folder].add(package)
            continue
        dispositions[path] = "parsed"
        if _LINKNAME.search(data):
            dispositions[path] = "parsed_with_linkname"
            invalid.add(folder)
        files[path] = data
        declarations = stage.setdefault("definitionOutcomes", Counter())
        packages[path] = package
        (test_scopes if is_test else scopes)[folder].add(package)
        imports[path] = specs

        for node in root.named_children:
            if node.type in ("const_declaration", "var_declaration", "type_declaration"):
                for spec in _package_specs(node):
                    for label in spec.children_by_field_name("name"):
                        name = _token(data, label).decode()
                        names[(*package, "", name)] += 1
                        kind = spec.child_by_field_name("type")
                        if spec.type == "type_spec" and kind is not None and kind.type == "struct_type":
                            structs[(*package, name)] += 1
                            structures[(*package, name)] = (path, _span(spec), _struct_fields(kind, data))
            elif node.type in ("function_declaration", "method_declaration"):
                label = node.child_by_field_name("name")
                name = _token(data, label).decode()
                receiver_name, pointer, receiver = b"", False, ""
                if node.type == "method_declaration":
                    receiver_node = node.child_by_field_name("receiver")
                    match = _RECEIVER.fullmatch(_token(data, receiver_node))
                    if match is None:
                        # Keep an unsupported spelling from making a competing
                        # method look unique when the receiver base is visible.
                        base = _receiver_base(data, node)
                        if base is not None:
                            names[(*package, base, name)] += 1
                        else:
                            invalid.add(folder)
                        definition_counts["unsupported_receiver"] += 1
                        declarations["unsupported_receiver"] += 1
                        continue
                    receiver_name, pointer, receiver_type = match.groups()
                    receiver = receiver_type.decode()
                names[(*package, receiver, name)] += 1
                body = node.child_by_field_name("body")
                if body is not None:
                    definitions.append(Definition(path, package, name, receiver, receiver_name, bool(pointer), node, body))
                else:
                    definition_counts["no_go_body"] += 1
                    declarations["no_go_body"] += 1

    unique = {}
    for item in definitions:
        outcomes = audit[item.path]["definitionOutcomes"]
        if names[item.key] != 1:
            definition_counts["ambiguous_declaration"] += 1
            outcomes["ambiguous_declaration"] += 1
        elif item.name == "_" or item.name == "init" and not item.receiver:
            definition_counts["not_addressable"] += 1
            outcomes["not_addressable"] += 1
        else:
            unique[item.key] = item
            outcomes["emitted"] += 1
    definition_counts["emitted"] = len(unique)
    blocked.update(folder for folder, packages in scopes.items() if len(packages) != 1)
    blocked.update(folder for folder, packages in variant_scopes.items() if packages - scopes.get(folder, set()))
    package_of = {folder: next(iter(packages)) for folder, packages in scopes.items() if len(packages) == 1}
    for folder, tests in test_scopes.items():
        ordinary = package_of.get(folder)
        if ordinary is not None:
            allowed = {ordinary, (folder, ordinary[1] + "_test")}
            if tests - allowed:
                test_blocked.add(folder)
        elif folder in scopes or len(tests) != 1 or next(iter(tests))[1].endswith("_test"):
            test_blocked.add(folder)

    def module_for(folder):
        directory = PurePosixPath(folder)
        return next((str(candidate) for candidate in (directory, *directory.parents) if str(candidate) in modules), None)

    for path, package in packages.items():
        folder, name = package
        module_root = module_for(folder)
        kind = "ordinary"
        if path.endswith("_test.go"):
            if folder in test_blocked:
                kind = "unproved_test_context"
            elif folder not in package_of:
                kind = "test_only_package"
            else:
                kind = "internal_test" if package == package_of[folder] else "external_test"
        audit[path].update(package=name, packageContext=kind, moduleRoot=module_root, module=modules.get(module_root))

    def package_imports(path):
        data = files[path]
        root = module_for(_directory(path))
        module = modules.get(root)
        bindings, unknown = defaultdict(list), False
        for spec in imports[path]:
            raw = _token(data, spec.child_by_field_name("path"))
            alias = spec.child_by_field_name("name")
            alias = _token(data, alias) if alias is not None else None
            if alias == b"_":
                continue
            match = _IMPORT.fullmatch(raw)
            destination = None
            if module and match:
                address = match[1].decode()
                if address == module or address.startswith(module + "/"):
                    suffix = address[len(module) + 1:]
                    folder = str(PurePosixPath(root) / suffix)
                    portable = not suffix or all(part not in ("", ".", "..") for part in suffix.split("/"))
                    current = packages[path]
                    ordinary = package_of.get(folder)
                    external_test = path.endswith("_test.go") and ordinary and current[1] == ordinary[1] + "_test"
                    if portable and (folder != current[0] or external_test) and module_for(folder) == root:
                        destination = package_of.get(folder)
                        if destination is not None and destination[1] == "main":
                            destination = None
            if alias == b"." or alias is None and destination is None:
                unknown = True
            else:
                bindings[alias if alias is not None else destination[1].encode()].append(destination)
        return bindings, unknown

    call_counts = Counter()
    calls = []
    field_proofs = defaultdict(set)
    imports_by_path = {path: package_imports(path) for path in files}
    for caller in unique.values():
        data = files[caller.path]
        bindings, unknown_import = imports_by_path[caller.path]
        locals_ = _local_bindings(data, caller.node, caller.body)
        owner = structures.get((*caller.package, caller.receiver))
        receiver_effects = _receiver_effects(data, caller, owner[2]) if owner and owner[2] else ()
        is_test = caller.path.endswith("_test.go")
        caller_blocked = blocked | test_blocked if is_test else blocked
        file_outcomes = audit[caller.path].setdefault("callOutcomes", Counter())
        module_missing = "_examples" in PurePosixPath(caller.path).parts and not modules.get(module_for(caller.package[0]))
        for call in _walk(caller.body):
            if call.type != "call_expression":
                continue
            # Closures are represented by their containing definition only.
            current = call.parent
            while current != caller.body and current.type != "func_literal":
                current = current.parent
            if current.type == "func_literal":
                file_outcomes["nested_function"] += 1
                continue
            if module_missing:
                file_outcomes["unproved_example_module"] += 1
                continue
            function = call.child_by_field_name("function")
            if function.type == "selector_expression" and (
                    match := _FIELD_SELECTOR.fullmatch(_token(data, function))):
                target, reason, witness = _resolve_field(caller, call, match.groups(), unique, names, structures,
                                                         caller_blocked, variant_names, locals_, receiver_effects)
                if target is not None:
                    span = _span(call)
                    calls.append((caller.key, target.key, span, reason))
                    field_proofs[(caller.key, target.key, span)].add(witness)
            else:
                target, reason = _resolve(caller, call, data, unique, structs, caller_blocked, variant_names,
                                          bindings, unknown_import, locals_)
                if target is not None and target.path.endswith("_test.go") and target.package != caller.package:
                    target, reason = None, "test_only_cross_package"
                if target is not None:
                    calls.append((caller.key, target.key, _span(call), reason))
            file_outcomes[reason] += 1
    for row in audit.values():
        call_counts.update(row.get("callOutcomes", {}))
    return files, unique, calls, dispositions, definition_counts, call_counts, modules.get("."), field_proofs


def _resolve_field(caller, call, selector, unique, names, structures, blocked, variants, locals_, receiver_effects):
    operand, field, member = selector
    package = caller.package
    if package[0] in blocked:
        return None, "incomplete_package", None
    if caller.key in variants or (*package, "", caller.receiver) in variants:
        return None, "variant_binding_overlap", None
    if operand != caller.receiver_name or operand in locals_:
        return None, "unproved_field_lexical_binding", None
    structure = structures.get((*package, caller.receiver))
    if structure is None or names[(*package, "", caller.receiver)] != 1:
        return None, "unproved_field_owner", None
    receiver_effect = next((offset for offset, exits_at in receiver_effects
                            if exits_at is None or call.start_byte < exits_at), None)
    if receiver_effect is not None:
        # Arguments are evaluated before dispatch. A later write inside an
        # enclosing loop can also occur before a subsequent visit to the call.
        if receiver_effect < call.end_byte:
            return None, "unproved_field_receiver_stability", None
        parent = call.parent
        while parent != caller.body:
            if parent.type == "for_statement" and receiver_effect < parent.end_byte:
                return None, "unproved_field_receiver_stability", None
            parent = parent.parent
        if any(node.type == "goto_statement" for node in _walk(caller.body)):
            return None, "unproved_field_receiver_stability", None
    field_path, _, fields = structure
    candidates = fields.get(field, ())
    if len(candidates) != 1 or candidates[0] is None:
        return None, "unproved_explicit_field", None
    receiver, field_span = candidates[0]
    key = (*package, receiver, member.decode())
    type_key = (*package, "", receiver)
    if type_key in variants or key in variants:
        return None, "variant_binding_overlap", None
    declaration = structures.get((*package, receiver))
    if declaration is None or names[type_key] != 1:
        return None, "unproved_field_type", None
    target = unique.get(key)
    if target is None:
        return None, "missing_or_ambiguous_declaration", None
    type_path, type_span, _ = declaration
    return target, "proved_concrete_field_receiver", ((field_path, field_span), (type_path, type_span))


def _resolve(caller, call, data, unique, structs, blocked, variants, imports, unknown_import, locals_):
    if caller.package[0] in blocked:
        return None, "incomplete_package"
    if caller.key in variants or caller.receiver and (*caller.package, "", caller.receiver) in variants:
        return None, "variant_binding_overlap"
    function = call.child_by_field_name("function")
    token = _token(data, function)
    if function.type == "identifier" and re.fullmatch(_IDENTIFIER, token):
        if unknown_import or token in imports or token in locals_ or token == caller.receiver_name:
            return None, "unproved_lexical_binding"
        key = (*caller.package, "", token.decode())
        reason = "proved_package_function"
    elif function.type == "selector_expression" and (match := _SELECTOR.fullmatch(token)):
        operand, member = match.groups()
        if operand in locals_:
            return None, "unproved_lexical_binding"
        if operand == caller.receiver_name:
            if structs[(*caller.package, caller.receiver)] != 1:
                return None, "unproved_receiver_type"
            key = (*caller.package, caller.receiver, member.decode())
            reason = "proved_concrete_receiver"
        else:
            targets = imports.get(operand, ())
            if unknown_import or len(targets) != 1 or targets[0] is None or not member[:1].isupper():
                return None, "unproved_selector_binding"
            if targets[0][0] in blocked:
                return None, "incomplete_package"
            if (*caller.package, "", operand.decode()) in variants:
                return None, "variant_binding_overlap"
            key = (*targets[0], "", member.decode())
            reason = "proved_module_import"
    else:
        return None, "unsupported_call_form"
    if key in variants:
        return None, "variant_binding_overlap"
    target = unique.get(key)
    return (target, reason) if target else (None, "missing_or_ambiguous_declaration")
