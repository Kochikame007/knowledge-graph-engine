"""Separate retained response format failures at the frozen Petclinic native witness gate."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import time
from kge_v5.acquisition.investigation import InvestigationTools
from kge_v5.proof.angular_http_caller import prove_get_method
from kge_v5.proof.guided_http import _role_witness
from kge_v5.providers.local_http_qualification import AngularLocalHttpQualification
from kge_v5.sources.evidence import Locator, SnapshotReader
from kge_v5.sources.registry import setup, approve_registry
from kge_v5.sources.source import LocalBinding, propose_source_scope, approve_source_scope

root = Path(sys.argv[1]).resolve()
artifacts = root / 'actualc11-approved'
enterprise = 'enterprise:petclinic-qe'
caller = 'repo:angular'
roles = tuple((role, '1', 'ollama-local:petclinic-' + role) for role in ('generation','verification'))
profile = AngularLocalHttpQualification.from_host_profile(enterprise, roles, {
    'callerRepositoryId': caller, 'providerRepositoryId': 'repo:rest',
    'runId':'shape-replay', 'sessionId':'shape-replay', 'runtimeDigest':'1'*64,
    'deploymentDigest':'2'*64, 'expires': int(time())+300})
policy = lambda actor, operation, target: actor == ('reviewer' if operation.startswith('approve_') else 'operator')
operator = {'actor':'operator','policy':policy}
reviewer = {'actor':'reviewer','policy':policy}
with TemporaryDirectory() as workspace:
    draft = setup(workspace, {'enterpriseId':enterprise,'repositories':[{'id':caller,'name':'Angular'}]}, **operator)
    approve_registry(workspace, draft, draft['digest'], **reviewer)
    proposal = propose_source_scope(workspace, enterprise, caller, profile.caller[1], **operator)
    scope = approve_source_scope(workspace, proposal, proposal['digest'], **reviewer)
    reader = SnapshotReader(workspace, scope, LocalBinding(caller, root/'angular', profile.caller_origin), **operator)
    expected_route = '/owners/{ownerId}'
    symbol, lines, _ = prove_get_method(profile.caller_path, reader.read(Locator(profile.caller_path)), expected_route)
    expected = {'method':'GET', 'path':expected_route, 'symbol':symbol}
    for number, (role, _, destination) in enumerate(roles, 1):
        capture = json.loads((artifacts / f'chat-{number}-result.json').read_bytes())
        plan = json.loads(capture['reply']['message']['content'])
        claim, = plan['candidates' if role == 'generation' else 'witnesses']
        tools = InvestigationTools(reader, destination=destination, max_reads=4, max_bytes=9002, **profile.options())
        observations = [{'result': tools.execute('read', {k: row[k] for k in ('path','startLine','endLine')})}
                        for row in profile.extents()]
        assert [[item['result']['observationId'], item['result']['evidence']['path']] for item in observations] == capture['offeredExcerpts']
        def check(candidate):
            return bool(_role_witness(reader, {'status':'AWAITING_VERIFICATION','candidates':[candidate],'results':observations},
                profile, kind='angular-http-call', attributes=expected, path=profile.caller_path, lines=lines))
        complete = {**claim, 'observationIds': ['observation:'+key for key in claim['observationIds']],
                    'anchorObservationId':'observation:'+claim['anchorObservationId']}
        canonical = {**complete, 'attributes':{**complete['attributes'],'method':'GET'}}
        method_only = {**claim, 'attributes':{**claim['attributes'],'method':'GET'}}
        alterations = {
            'wrongAnchor': {**canonical, 'anchorObservationId': canonical['observationIds'][0]},
            'missing': {**canonical, 'observationIds': canonical['observationIds'][:-1]},
            'duplicate': {**canonical, 'observationIds': canonical['observationIds'][:3]+[canonical['observationIds'][0]]},
            'foreign': {**canonical, 'observationIds': canonical['observationIds'][:3]+['observation:'+'0'*64]},
            'wrongRoute': {**canonical, 'attributes':{**canonical['attributes'],'path':'/other'}},
            'wrongMethod': {**canonical, 'attributes':{**canonical['attributes'],'method':'POST'}},
        }
        result = {'raw':check(claim),'fullIdsOnly':check(complete),'upperMethodOnly':check(method_only),
                  'fullIdsAndCanonicalMethod':check(canonical), **{name:check(value) for name,value in alterations.items()}}
        assert result['fullIdsAndCanonicalMethod'] and not result['raw'] and not result['upperMethodOnly']
        assert result['fullIdsOnly'] == (role == 'generation') and not any(result[name] for name in alterations)
        print(json.dumps({'role':role, 'nativeWitnessAccepted':result}))
