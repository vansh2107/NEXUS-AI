import sys, json

data = sys.stdin.read()
items = [json.loads(line) for line in data.strip().split('\n') if line.strip()]
for item in items:
    if item[1] is not None:
        mut = item[0]['mutations'][0]
        result = item[1]
        print(f'{mut["module_path"]}::{mut["definition_name"]} {mut["operator_name"]} -> {result}')