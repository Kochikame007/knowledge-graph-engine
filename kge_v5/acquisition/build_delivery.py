"""Static Maven, Compose and GitHub Actions declarations."""

import re
import xml.etree.ElementTree as ET

from kge_v5.acquisition.declaration_support import _safe_definition
from kge_v5.sources.evidence import Locator
from kge_v5.acquisition.mechanisms import PartialInspection
from kge_v5.sources.registry import RegistryError
from kge_v5.yaml_subset import documents


def _maven(path, text, *, literal_modules=False):
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.IGNORECASE):
        raise ValueError("unsupported XML declaration")
    root = ET.fromstring(text)
    if literal_modules:
        # The standalone lane needs an unambiguous literal project declaration.
        namespace = "{http://maven.apache.org/POM/4.0.0}" if root.tag.startswith("{") else ""
        if (root.tag != namespace + "project" or len(root.findall(namespace + "artifactId")) != 1
                or len(root.findall(namespace + "modules")) > 1
                or any(element.tag != namespace + "module" or len(element) or element.attrib
                       for group in root.findall(namespace + "modules") for element in group)
                or any(element.tag not in {namespace + name for name in ("artifactId", "modules")}
                       for element in root if element.tag.rsplit("}", 1)[-1] in {"artifactId", "modules"})):
            raise ValueError("ambiguous Maven declaration")
    for element in root.iter():
        element.tag = element.tag.rsplit("}", 1)[-1]
    if root.tag != "project":
        raise ValueError("not a Maven project")

    def xml_fields(element, names):
        return {name: element.findtext(name) for name in names}

    facts = []
    fields = xml_fields(root, ("groupId", "artifactId", "version", "packaging"))
    if fields["artifactId"]:
        facts.append({"kind": "build.maven-project", **fields, "packaging": fields["packaging"] or "jar",
                      "packagingDeclared": fields["packaging"] is not None, "modules": [
            item.text.strip() for item in root.findall("modules/module") if item.text and item.text.strip()
        ]})
    parent = root.find("parent")
    if parent is not None:
        facts.append({"kind": "build.parent", **xml_fields(parent, ("groupId", "artifactId", "version"))})
    for profile in [root, *root.findall("profiles/profile")]:
        scope = {"profile": profile.findtext("id") if profile is not root else None}
        for item in profile.findall("properties/*"):
            facts.append({"kind": "build.property", "name": item.tag, "value": item.text, **scope})
        for dependency in profile.findall("dependencies/dependency"):
            fields = xml_fields(dependency, ("groupId", "artifactId", "version", "scope"))
            fields["declaredVersion"] = fields.pop("version")
            facts.append({"kind": "dependency.maven.declared", **fields, **scope})
        for dependency in profile.findall("dependencyManagement/dependencies/dependency"):
            facts.append({"kind": "build.dependency-management", **scope,
                          **xml_fields(dependency, ("groupId", "artifactId", "version", "type", "scope"))})
        for plugin in profile.findall("build/plugins/plugin"):
            facts.append({"kind": "build.plugin", **scope, **xml_fields(plugin, ("groupId", "artifactId", "version"))})
            if (profile is root and plugin.findtext("groupId") == "org.openapitools"
                    and plugin.findtext("artifactId") == "openapi-generator-maven-plugin"
                    and plugin.find("configuration") is None):
                executions = plugin.findall("executions/execution")
                for execution in executions:
                    config = execution.find("configuration")
                    if config is None or not any(goal.text == "generate" for goal in execution.findall("goals/goal")):
                        continue
                    spec = config.findtext("inputSpec", "").removeprefix("${project.basedir}/")
                    package = config.findtext("apiPackage", "")
                    options = config.find("configOptions")
                    if (config.findtext("generatorName") == "spring"
                            and config.findtext("library") == "spring-boot"
                            and config.findtext("generateApis") == "true"
                            and options is not None and options.findtext("interfaceOnly") == "true"
                            and options.findtext("useTags") == "true"
                            and not any("namemapping" in item.tag.lower() or "suffix" in item.tag.lower()
                                        and item.tag != "modelNameSuffix" or "prefix" in item.tag.lower()
                                        for item in config.iter())
                            and re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", package)):
                        try:
                            spec = Locator(spec).path
                        except RegistryError:
                            continue
                        facts.append({"kind": "build.openapi-generator", "specification": spec, "package": package})
    if not fields["artifactId"]:
        raise PartialInspection(facts, "MAVEN_ARTIFACT_ID_UNAVAILABLE")
    return facts


def _compose(path, text):
    parsed = list(documents(text))
    if len(parsed) != 1 or not isinstance(services := parsed[0].get("services"), dict):
        raise ValueError("expected Compose services")
    facts = []
    for name, settings in services.items():
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) or not isinstance(settings, dict):
            continue
        fact = {"kind": "pipeline.compose-service.declared", "name": name,
                "buildDeclared": "build" in settings, "imageDeclared": "image" in settings}
        headers = [line for line, text_line in enumerate(text.splitlines(), 1)
                   if re.fullmatch(rf" +{re.escape(name)}:", text_line)]
        if len(headers) == 1:
            fact["sourceSpans"] = [[headers[0], headers[0]]]
        facts.append(fact)
    if len(facts) != len(services):
        raise PartialInspection(facts, "UNSUPPORTED_COMPOSE_DECLARATION", len(services) - len(facts))
    return facts


def _workflow(path, text):
    facts = []
    unresolved = 0
    job_id = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
    try:
        records = list(documents(text))
    except ValueError:
        raise PartialInspection([], "UNSUPPORTED_WORKFLOW_YAML") from None
    if len(records) != 1 or not isinstance(jobs := records[0].get("jobs"), dict):
        raise PartialInspection([], "UNSUPPORTED_WORKFLOW_JOBS")
    workflow = records[0]
    trigger = workflow.get("on", [])
    triggers = list(trigger) if isinstance(trigger, (dict, list)) else [trigger]
    if any(not isinstance(event, str) or not job_id.fullmatch(event) for event in triggers):
        triggers, unresolved = [], unresolved + 1
    name = workflow.get("name") if isinstance(workflow.get("name"), str) else path.stem
    facts.append({"kind": "pipeline.workflow.declared", "name": name, "triggers": sorted(triggers)})
    for job, data in jobs.items():
        if not job_id.fullmatch(job) or not isinstance(data, dict):
            unresolved += 1
            continue
        needs = data.get("needs", [])
        needs = [needs] if isinstance(needs, str) else needs
        if not isinstance(needs, list) or any(not isinstance(dep, str) or not job_id.fullmatch(dep) for dep in needs):
            needs, unresolved = [], unresolved + 1
        fact = {"kind": "pipeline.job.declared", "name": job, "needs": needs}
        runner = data.get("runs-on")
        if isinstance(runner, str) and re.fullmatch(r"[\w.-]+", runner):
            fact["declaredRunner"] = [runner]
        elif isinstance(runner, list) and all(isinstance(label, str) and re.fullmatch(r"[\w.-]+", label)
                                             for label in runner):
            fact["declaredRunner"] = runner
        elif runner is not None:
            unresolved += 1
        if target := data.get("uses"):
            if isinstance(target, str) and re.fullmatch(r"[\w./@-]+", target):
                fact["reusableWorkflow"] = target
            else:
                unresolved += 1
        facts.append(fact)
        steps = data.get("steps", [])
        if not isinstance(steps, list):
            unresolved += 1
            continue
        for index, step in enumerate(steps):
            if not isinstance(step, dict):
                unresolved += 1
                continue
            label = step.get("name") if isinstance(step.get("name"), str) else str(index + 1)
            if isinstance(command := step.get("run"), str):
                facts.append({"kind": "pipeline.command.declared", "name": label, "job": job,
                              "step": index, "command": _safe_definition(command)})
            uses = step.get("uses")
            if isinstance(uses, str) and re.fullmatch(r"actions/upload-artifact@[\w.-]+", uses):
                options = step.get("with")
                artifact = options.get("name", "artifact") if isinstance(options, dict) else "artifact"
                location = options.get("path") if isinstance(options, dict) else None
                if (isinstance(artifact, str) and isinstance(location, str) and location
                        and "$" not in artifact and "$" not in location):
                    facts.append({"kind": "pipeline.artifact.declared", "name": artifact,
                                  "job": job, "step": index, "location": location})
                else:
                    unresolved += 1
    if unresolved:
        raise PartialInspection(facts, "UNSUPPORTED_WORKFLOW_DECLARATION", unresolved)
    return facts
