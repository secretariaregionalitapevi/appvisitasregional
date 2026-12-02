from pathlib import Path
import json
p=Path('ColorAdminApp/assets/darpe/fields.json')
fields=json.loads(p.read_text(encoding='utf-8'))
for f in fields:
    if f.get('checkbox'):
        f['clear'][1]=384.25
        f['clear'][3]=10.5
    elif f['baseline']<310:
        f['baseline']-=3
        f['x']+=1.5 if f['key'] not in ('ddd_formatted','telefone') else 3.75
        f['width']-=3
p.write_text(json.dumps(fields,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
p=Path('ColorAdminApp/modules/darpe_approved_pdf.py')
s=p.read_text(encoding='utf-8').replace("(' de', 'regular', 10, False)","('  de  ', 'regular', 12, False)")
p.write_text(s,encoding='utf-8')
p=Path('../APP_FICHA_DARPE/src/pdf.js')
s=p.read_text(encoding='utf-8').replace("[' de','regular',10]","['  de  ','regular',12]")
Path('tmp/darpe-modelo/pdf-spacing.js').write_text(s,encoding='utf-8')
