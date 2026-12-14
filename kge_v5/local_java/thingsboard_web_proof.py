"""Static witnesses for the conditional ThingsBoard Dashboard device request."""

import re

from kge_v5.acquisition.javascript_declarations import typescript_source_views
from kge_v5.proof.angular_relative_get import prove_relative_get
from kge_v5.sources.registry import RegistryError

from .proof import _COMMENTS_OR_LITERALS, _blank, _spring_witnesses


UI = "ui-ngx/src/app/"
HOME = UI + "modules/home/"
DASH = HOME + "components/dashboard-page/"
STATE = DASH + "states/"
CONTROLLER = "application/src/main/java/org/thingsboard/server/controller/DeviceController.java"
ROUTE = HOME + "pages/dashboard/dashboard-routing.module.ts"
PAGE = DASH + "dashboard-page.component.ts"
DEVICE = UI + "core/http/device.service.ts"


class Witnesses:
    """Read only named tracked files and retain the exact matching line ranges."""

    def __init__(self, read, cite):
        self.read = read
        self.cite = cite
        self.views = {}

    def match(self, path, pattern):
        if path not in self.views:
            source = self.read(path).decode("utf-8-sig")
            if path.endswith(".html"):
                source = re.sub(r"<!--.*?-->", lambda m: re.sub(r"[^\n]", " ", m[0]), source, flags=re.S)
                self.views[path] = source, source
            elif path.endswith(".json"):
                text, _ = typescript_source_views(source)
                self.views[path] = text, text
            else:
                self.views[path] = typescript_source_views(source)
        text, code = self.views[path]
        found = [m for m in re.finditer(pattern, text, re.M)
                 if not m[0][0].isspace() and code[m.start()] == m[0][0]]
        if len(found) != 1:
            raise RegistryError("WEB_FLOW_WITNESS_UNPROVED", (path,))
        match = found[0]
        span = (text.count("\n", 0, match.start()) + 1, text.count("\n", 0, match.end()) + 1)
        return match, self.cite(path, span)

    def all(self, path, *patterns):
        return [self.match(path, pattern)[1] for pattern in patterns]


def extract(read, cite):
    """Prove a named declaration chain. This does not prove deployed routing."""
    w = Witnesses(read, cite)
    page = w.all(ROUTE,
                 r"import\s*\{\s*DashboardPageComponent\s*\}\s*from\s*'@home/components/dashboard-page/dashboard-page.component'",
                 r"const routes: Routes = \[\s*\{\s*path:\s*'dashboards'",
                 r"path:\s*':dashboardId',\s*component:\s*DashboardPageComponent,",
                 r"RouterModule\.forChild\(routes\)")
    page += w.all(PAGE, r"@Component\(\{[^{}]*?templateUrl:\s*'\./dashboard-page.component.html'[\s\S]{0,460}?export class DashboardPageComponent\b")
    page += w.all("ui-ngx/tsconfig.json", r"\"@home/\*\"\s*:\s*\[\s*\"src/app/modules/home/\*\"\s*\]")
    call = w.all(DASH + "dashboard-page.component.html",
                 r"<tb-states-component\b[^>]*?\[statesControllerId\]=\"isEdit \? 'default' : dashboardConfiguration\.settings\.stateControllerId\"")
    call += w.all(STATE + "states-component.directive.ts", r"@Directive\(\{\s*selector:\s*'tb-states-component'",
                  r"let stateControllerData = this\.statesControllerService\.getStateController\(this\.statesControllerId\);[\s\S]{0,650}?this\.viewContainerRef\.createComponent\(stateControllerData\.component\)")
    call += w.all(STATE + "states-controller.service.ts", r"this\.statesControllers\[stateControllerId\] = \{\s*component: stateControllerComponent",
                  r"return this\.statesControllers\[stateControllerId\];")
    call += w.all(STATE + "states-controller.module.ts", r"import\s*\{\s*EntityStateControllerComponent\s*\}\s*from\s*'@home/components/dashboard-page/states/entity-state-controller.component'",
                  r"this\.statesControllerService\.registerStatesController\('entity', EntityStateControllerComponent\)")
    call += w.all(STATE + "entity-state-controller.component.ts",
                  r"import\s*\{\s*EntityService\s*\}\s*from\s*'@core/http/entity.service'",
                  r"export class EntityStateControllerComponent\b[\s\S]{0,700}?private entityService: EntityService,",
                  r"public openState\([^\n]+\{\s*if \(this\.states && this\.states\[id\]\) \{\s*this\.resolveEntity\(params\)\.subscribe\(",
                  r"private resolveEntity\(params: StateParams\): Observable<void> \{[\s\S]{0,600}?if \(params && params\.entityId && params\.entityId\.id && params\.entityId\.entityType\) \{\s*if \(this\.isEntityResolved\(params\)\) \{\s*return of\(null\);\s*\} else \{\s*return this\.entityService\.getEntity\(params\.entityId\.entityType as EntityType,\s*params\.entityId\.id,\s*\{ignoreLoading: true, ignoreErrors: true\}\)\.pipe\(")
    call += w.all(UI + "core/http/entity.service.ts",
                  r"import\s*\{\s*DeviceService\s*\}\s*from\s*'@core/http/device.service'",
                  r"export class EntityService\b[\s\S]{0,300}?private deviceService: DeviceService,",
                  r"private getEntityObservable\(entityType: EntityType, entityId: string,[\s\S]{0,350}?switch \(entityType\) \{\s*case EntityType\.DEVICE:\s*observable = this\.deviceService\.getDevice\(entityId, config\);\s*break;",
                  r"public getEntity\(entityType: EntityType, entityId: string,[\s\S]{0,280}?const entityObservable = this\.getEntityObservable\(entityType, entityId, config\);\s*if \(entityObservable\) \{\s*return entityObservable;")
    call += w.all("ui-ngx/tsconfig.json", r"\"@core/\*\"\s*:\s*\[\s*\"src/app/core/\*\"\s*\]")
    request_proof = prove_relative_get(read(DEVICE).decode("utf-8-sig"), "DeviceService", "getDevice")
    if request_proof is None:
        raise RegistryError("WEB_FLOW_WITNESS_UNPROVED", (DEVICE,))
    request = [cite(DEVICE, span) for span in request_proof.evidence_spans]
    path = request_proof.path
    source = read(CONTROLLER).decode("utf-8-sig")
    # Strip these non-routing annotations for the existing direct-method recognizer.
    # Preserve every offset so the citations cover the original declarations.
    code = _COMMENTS_OR_LITERALS.sub(_blank, source)
    transparent = {
        "ResponseBody": ("org.springframework.web.bind.annotation", r"@ResponseBody\b(?!\s*\()"),
        "Parameter": ("io.swagger.v3.oas.annotations", r"@Parameter\(description\s*=\s*\w+\)"),
        "PathVariable": ("org.springframework.web.bind.annotation", r"@PathVariable\(\w+\)"),
    }
    for name, (package, pattern) in transparent.items():
        imports = re.findall(rf"(?m)^import\s+([\w.]+\.{name});", code)
        if imports == [f"{package}.{name}"]:
            for annotation in reversed(list(re.finditer(pattern, code))):
                start, end = annotation.span()
                source = source[:start] + _blank(annotation) + source[end:]
    _, witnesses, _, _ = _spring_witnesses(CONTROLLER, source, False)
    matches = [(fact, spans) for fact, spans in witnesses if fact["method"] == "GET" and fact["path"] == path]
    if len(matches) != 1:
        raise RegistryError("WEB_FLOW_HANDLER_UNPROVED")
    handler, spans = matches[0]
    handler_evidence = [cite(CONTROLLER, (source.count("\n", 0, start) + 1, source.count("\n", 0, end) + 1))
                        for start, end in spans]
    return {"page": page, "request": request, "calls": call, "handler": handler_evidence,
            "path": path, "symbol": handler["routeOwner"] + "." + handler["handler"]}
