import json
import sys

for line in sys.stdin:
    line = line.strip()
    if line.startswith('['):
        data = json.loads(line)
        if isinstance(data, list) and len(data) > 0:
            work_item = data[0]
            if 'mutations' in work_item:
                for m in work_item['mutations']:
                    if 'Eq_Lt' in m.get('operator_name', ''):
                        job_id = work_item.get('job_id', '')
                        op = m.get('operator_name', '')
                        occ = m.get('occurrence', '')
                        pos = m.get('start_pos', '')
                        dfn = m.get('definition_name', '')
                        print(f'Job: {job_id}, Op: {op}, Occ: {occ}, Pos: {pos}, Def: {dfn}')