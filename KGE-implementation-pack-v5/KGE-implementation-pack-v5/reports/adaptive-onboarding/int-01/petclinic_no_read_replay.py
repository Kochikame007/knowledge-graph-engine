"""Replay the retained source-free failure against the frozen pre-fix engine."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from time import time
from types import SimpleNamespace
from kge_v5.acquisition.adaptive import AdaptiveBudget, run_investigation
from kge_v5.providers.local_http_prompt import prompt_bound, render_text
from kge_v5.providers.local_http_qualification import AngularLocalHttpQualification, LocalHttpAttempts
from kge_v5.providers.model_ollama import OllamaProvider

base = Path(sys.argv[1]).resolve()
request = json.loads((base/'chat-1-request.json').read_bytes())
reply = json.loads((base/'chat-1-result.json').read_bytes())['reply']
requirement_id = request['envelope']['format']['properties']['requirementId']['const']
roles = tuple((role, '1', 'ollama-local:'+role) for role in ('generation','verification'))
scope = SimpleNamespace(enterprise='enterprise:petclinic-qe', repository_id='repo:angular', registry_revision='offline')
profile = AngularLocalHttpQualification.from_host_profile(scope.enterprise, roles, {
    'callerRepositoryId': 'repo:angular', 'providerRepositoryId': 'repo:rest', 'runId': 'capture-replay',
    'sessionId': 'capture-replay', 'runtimeDigest': '1'*64, 'deploymentDigest': '2'*64, 'expires': int(time())+300})
outer = {'binding':'capture-replay'}
attempts = LocalHttpAttempts(profile, outer, lambda _state: None, profile.session_id, 30, lambda _role: None, ())
reader = SimpleNamespace(_scope=scope, snapshot_id='offline', _protected_values=(), authorize=lambda _dest: None)
def prohibited(*_args): raise AssertionError('unexpected source tool')
tools = SimpleNamespace(reader=reader, destination=roles[0][2], root='.', excluded_roots=(), allowed_tools=('read',),
    max_reads=4, max_bytes=9002, source_reads=0, source_bytes=0, execute=prohibited)
objective = request['envelope']['messages'][1]['content'].splitlines()[1]
content = request['envelope']['messages'][1]['content']
assert content.count('\u2026') == 3 and '\ufffd' not in content
rendered = render_text(request['envelope']['messages'])
assert '…' in rendered and '<|im_start|>user' in rendered
def transport(envelope, deadline, *, authorize):
    authorize()
    wire = json.dumps(envelope, ensure_ascii=True, allow_nan=False).encode('ascii')
    assert envelope == request['envelope']
    assert sha256(wire).hexdigest() == request['requestSha256'] and len(wire) == 2459
    assert prompt_bound(envelope) == request['bound'] == 1333
    return OllamaProvider._decode_chat(SimpleNamespace(model=envelope['model']), reply, requirement_id, 'candidates')
def invoke(packet):
    return attempts.invoke('generation', packet, transport, attempts.envelope(packet))
result = run_investigation(
    {'requirementId': requirement_id, 'category':'call','scope':'.','objective':objective,'readExtents':profile.extents()},
    tools, invoke, budget=AdaptiveBudget(model_calls=4, tool_calls=4, input_bytes=16384, output_bytes=16384),
    http_call='angular', local_attempts=attempts)
assert result['status']=='UNSUPPORTED_INTERPRETATION' and result['reason']=='PLANNER_STOP'
assert result['metrics']['sourceReads']==0 and result['metrics']['reportedTokens']==449
assert len(outer['localHttpUsage']['attempts'])==1 and outer['localHttpUsage']['attempts'][0]['outcome']=='APPLIED'
print(json.dumps({'wireBytes':2459,'wireSha256':request['requestSha256'],'renderBound':1333,
    'placeholderRoundTrip':True,'status':result['status'],'reason':result['reason'],'calls':result['metrics']['modelCalls'],
    'reportedTokens':result['metrics']['reportedTokens'],'sourceReads':result['metrics']['sourceReads']}))
