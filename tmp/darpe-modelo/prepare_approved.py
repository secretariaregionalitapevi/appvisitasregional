from pathlib import Path
import json, shutil, hashlib
import pymupdf as fitz

source = next((Path.home() / 'Downloads').glob('*LUIZ CARLOS SILVA*.pdf'))
assets = Path('ColorAdminApp/assets/darpe')
pdf = fitz.open(source)
page = pdf[0]
rectangles = []
for block in page.get_text('dict')['blocks']:
    for line in block.get('lines', []):
        for span in line['spans']:
            if (span['font'] == 'Arial-BoldMT' and span['size'] >= 11) or (span['font'] == 'ArialMT' and span['size'] == 12):
                rectangles.append(fitz.Rect(span['bbox']))
# O cabeçalho varia conforme município/data, com os mesmos tipos e alinhamento do aprovado.
rectangles.append(fitz.Rect(20, 66, 582, 83))
for rect in rectangles:
    page.add_redact_annot(rect, fill=False)
page.apply_redactions(images=0, graphics=0)
pdf.set_metadata({'title': 'PEDIDO DE INSCRIÇÃO NO D.A.R.P.E', 'subject': 'Modelo aprovado DARPE'})
pdf.del_xml_metadata()
pdf.save(assets / 'modelo.pdf', garbage=4, deflate=True)
pdf.close()
fields=[]
def add(key,x,baseline,width,size=12,**kw):
    fields.append(dict(key=key,x=x,baseline=baseline,width=width,size=size,font='bold',uppercase=True,**kw))
for key,x,y,width in [
 ('nome_completo',26.5,134.0845,400),('nivel_sam',438.25,134.0845,131),
 ('comum_congregacao',26.5,162.35,400),('instrumento_oficializado',438.25,162.35,131),
 ('cpf',26.5,190.6155,127),('rg',163.75,190.6155,127),('data_nascimento',301,190.6155,129),('sexo',438.25,190.6155,131),
 ('estado_civil',26.5,218.881,263),('data_batismo',301,218.881,263),
 ('logradouro',26.5,247.1465,263),('numero',301,247.1465,129),('complemento',438.25,247.1465,131),
 ('bairro',26.5,275.412,127),('cidade_endereco',163.75,275.412,127),('uf',301,275.412,129),('cep',438.25,275.412,131),
]: add(key,x,y,width)
add('ddd_formatted',24.25,302.7395,127,11)
add('telefone',161.5,302.7395,402,11)
for key,y in [('anciao',628.0576),('cooperador',673.2238),('encarregado_regional',718.3901),('encarregado_local',763.5563)]:
    add(key,38.5,y,246,11)
for key,x in [('darpe_ministerio',56.2),('darpe_atendente',125.4),('darpe_colaborador',197.4),('darpe_encarregado',322.4),('darpe_musico',406),('darpe_organista',461.3)]:
    fields.append(dict(key=key,x=x+.5,baseline=392.0,width=7,size=7,font='regular',checkbox=True,
                       clear=[x-1.5,383.7,10.5,12],box=[x,385.9,6.9,6.9]))
(assets/'fields.json').write_text(json.dumps(fields,ensure_ascii=False,indent=2),encoding='utf-8')
style={'header':{'right':580.7,'baseline':78.6819,'clear':[20,66,562,18]},
       'handwritten_region':[20,484,581,583],
       'states':dict(zip('AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split(),
       ['ACRE','ALAGOAS','AMAPÁ','AMAZONAS','BAHIA','CEARÁ','DISTRITO FEDERAL','ESPÍRITO SANTO','GOIÁS','MARANHÃO','MATO GROSSO','MATO GROSSO DO SUL','MINAS GERAIS','PARÁ','PARAÍBA','PARANÁ','PERNAMBUCO','PIAUÍ','RIO DE JANEIRO','RIO GRANDE DO NORTE','RIO GRANDE DO SUL','RONDÔNIA','RORAIMA','SANTA CATARINA','SÃO PAULO','SERGIPE','TOCANTINS']))}
(assets/'style.json').write_text(json.dumps(style,ensure_ascii=False,indent=2),encoding='utf-8')
for name,source_name in [('Arial.ttf','arial.ttf'),('Arial-Bold.ttf','arialbd.ttf'),('Arial-Black.ttf','ariblk.ttf')]:
    shutil.copyfile(Path('C:/Windows/Fonts')/source_name,assets/name)
(assets/'source.json').write_text(json.dumps({'source':source.name,'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
 'template_sha256':hashlib.sha256((assets/'modelo.pdf').read_bytes()).hexdigest(),
 'handwriting':'Local, data, nome e assinatura do voluntário permanecem integralmente em branco.',
 'fonts':'Arial 12 negrito nos dados; Arial 11 negrito no ministério e telefone; Arial 12 no cabeçalho; títulos do próprio PDF aprovado.'},ensure_ascii=False,indent=2),encoding='utf-8')
blank=fitz.open(assets/'modelo.pdf')
assert 'LUIZ CARLOS SILVA' not in blank[0].get_text()
blank[0].get_pixmap(matrix=fitz.Matrix(1.1,1.1)).save('tmp/darpe-modelo/aprovado-em-branco.png')
print('Modelo aprovado preparado sem os dados de exemplo e sem campos automáticos na área manuscrita.')
