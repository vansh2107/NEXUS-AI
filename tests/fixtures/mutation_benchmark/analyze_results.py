import json

with open('dump.json') as f:
    data = f.read()

items = [json.loads(line) for line in data.strip().split('\n') if line.strip()]
survived = [item for item in items if item[1] is not None and item[1].get('test_outcome') == 'survived']
killed = [item for item in items if item[1] is not None and item[1].get('test_outcome') == 'killed']
errors = [item for item in items if item[1] is not None and item[1].get('worker_outcome') != 'normal']

print(f'Total: {len(items)}')
print(f'Executed: {sum(1 for i in items if i[1] is not None)}')
print(f'Killed: {len(killed)}')
print(f'Survived: {len(survived)}')
print(f'Errors: {len(errors)}')
print()
print('Surviving mutations:')
for item in survived:
    mut = item[0]['mutations'][0]
    print(f'  {mut["module_path"]}::{mut["definition_name"]} {mut["operator_name"]}')