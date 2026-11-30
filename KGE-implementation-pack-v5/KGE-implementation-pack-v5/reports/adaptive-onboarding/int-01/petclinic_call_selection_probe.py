"""Read-only native call-occurrence and renderer sizing controls for the retained Petclinic run."""

import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

from kge_v5.acquisition.angular import parse
from kge_v5.acquisition.javascript_declarations import typescript_source_views
from kge_v5.proof.angular_http_caller import prove_get_method
from kge_v5.providers.local_http_prompt import prompt_bound

root = Path(sys.argv[1]).resolve()
captures = root / 'actual1c6-approved'
audit = json.loads((captures / 'contract-audit.json').read_bytes())
approved = json.loads((captures / 'extents.json').read_bytes())
anchor, = [extent for extent in approved if extent['path'].endswith('owner.service.ts')]
pin = '9b5c39c0ec4f04b2ceee40611ccf4a39af46e4fe'
if subprocess.check_output(['git','-C',str(root/'angular'),'rev-parse','HEAD'],text=True).strip() != pin:
    raise AssertionError('wrong pin')
source = subprocess.check_output(['git','-C',str(root/'angular'),'show',f"{pin}:{anchor['path']}"],text=True,encoding='utf-8')
path = anchor['path']

def select(source, lines, verb):
    text, code = typescript_source_views(source)
    facts, _ = parse(PurePosixPath(path), text, code)
    matched = [row for row in facts if row['method'] == verb and tuple(row['sourceSpans'][-1]) == lines]
    if len(matched) != 1:
        return None
    candidate, = matched
    qualified = prove_get_method(path, source, candidate['path'])
    if qualified is None or qualified[2] != lines:
        return None
    return {"route": candidate['path'], "symbol": qualified[0], "methodLines": qualified[1]}

for role in audit['roles']:
    occurrence, = role['canonical']
    attrs = occurrence['attributes']
    assert attrs == {'method':'GET','path':'/{ownerId}','symbol':'getOwnerById'}
    assert prove_get_method(path, source, attrs['path']) is None
    assert not {'firstLine','lastLine'} <= attrs.keys()
exact = (53,54)
assert anchor['startLine'] <= exact[0] <= exact[1] <= anchor['endLine']
assert select(source,exact,'GET') == {
    'route':'/owners/{ownerId}', 'symbol':'OwnerService.getOwnerById', 'methodLines':(52,54)}
assert not any((select(source, (53,53), 'GET'),select(source, exact, 'POST'),select(source, (47,48), 'GET')))
renamed = source.replace('OwnerService','LibraryService').replace('getOwnerById','findCopy').replace(
    "'owners'","'copies'").replace('ownerId','copyId')
assert select(renamed,exact,'GET') == {
    'route':'/copies/{copyId}', 'symbol':'LibraryService.findCopy', 'methodLines':(52,54)}

# Estimate line-number presentation alone using the exact retained messages and pinned in-process renderer.
bounds = []
for number in (1,2):
    retained = json.loads((captures / f'chat-{number}-request.json').read_bytes())
    envelope = retained['envelope']
    original = prompt_bound(envelope)
    content = envelope['messages'][1]['content']
    pattern = re.compile(r'(?ms)(^Excerpt [^\n]+\n)(.*?)(?=^Excerpt |^End of evidence\.)')
    def label(match):
        lines = match[2].splitlines(keepends=True)
        return match[1]+''.join(f'{index+1}: {line}' for index,line in enumerate(lines))
    labelled, count = pattern.subn(label, content)
    assert count == 4
    envelope['messages'][1]['content'] = labelled
    bounds.append([original,prompt_bound(envelope)])
print(json.dumps({'retainedRolesStillMissingOccurrence':2,'relativeCallRange':[30,31],
                  'nativeSelectedCall':select(source,exact,'GET'),
                  'renamedControl':select(renamed,exact,'GET'),'illustrativeRendererBounds':bounds,
                  'wrongSpanMethodAndNeighbourWithheld':True,'inference':0}))
