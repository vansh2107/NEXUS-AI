import json
import sys

data = sys.stdin.read()
items = [json.loads(line) for line in data.strip().split('\n') if line.strip()]
survived = [item for item in items if item[1] is not None and item[1].get('test_outcome') == 'survived']
killed = [item for item in items if item[1] is not None and item[1].get('test_outcome') == 'killed']
executed = [item for item in items if item[1] is not None]

print('Total:', len(items))
print('Executed:', len(executed))
print('Killed:', len(killed))
print('Survived:', len(survived))
print()
print('Surviving mutations:')
for item in survived:
    mut = item[0]['mutations'][0]
    print('  {}::{} {}'.format(mut['module_path'], mut['definition_name'], mut['operator_name']))