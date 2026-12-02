from pathlib import Path
p=Path.cwd()
assert p.name=='APP_FICHA_DARPE'
f=p/'src/pdf.js';s=f.read_text(encoding='utf-8')
s=s.replace('async function makePdf(record){', '''let metricFonts;
function validatePdfData(raw){
 const style=JSON.parse(read('style.json')),fields=JSON.parse(read('fields.json')),data=values(raw,style);
 if(!metricFonts)metricFonts={regular:fontkit.create(read('Arial.ttf')),bold:fontkit.create(read('Arial-Bold.ttf'))};
 for(const field of fields){if(field.checkbox)continue;let text=String(data[field.key]??'').replace(/[\\r\\n\\t]+/g,' ');if(field.uppercase)text=text.toLocaleUpperCase('pt-BR');const font=metricFonts[field.font],width=font.layout(text).glyphs.reduce((sum,glyph)=>sum+glyph.advanceWidth,0)*field.size/font.unitsPerEm;if(width>field.width)throw Object.assign(Error('O conteúdo de '+field.key.replaceAll('_',' ')+' excede o espaço do modelo aprovado. Revise o campo.'),{status:400});}
}
async function makePdf(record){
 validatePdfData(record.dados);''')
s=s.replace('module.exports={makePdf,dateBR,stamp,filename};','module.exports={makePdf,dateBR,stamp,filename,validatePdfData};')
f.write_text(s,encoding='utf-8')
f=p/'src/server.js';s=f.read_text(encoding='utf-8').replace("const {makePdf,filename}=require('./pdf');", "const {makePdf,filename,validatePdfData}=require('./pdf');")
s=s.replace("     const saved=await store.reserve(","     validatePdfData(data);\n     const saved=await store.reserve(")
f.write_text(s,encoding='utf-8')
f=p/'tests/server.test.js';s=f.read_text(encoding='utf-8')+'''
test('dados que não cabem na fonte aprovada são rejeitados antes de reservar uma ficha',async t=>{const ctx=await app(t);const raw={...payload(),nome_completo:'Pessoa '+ 'W'.repeat(100)};const response=await fetch(ctx.origin+'/ficha_darpe/api/fichas',{method:'POST',headers:{Cookie:ctx.cookie,'X-CSRF-Token':ctx.csrf,'Content-Type':'application/json'},body:JSON.stringify(raw)});assert.equal(response.status,400);assert.equal(ctx.records.size,0);assert.match((await response.json()).error,/modelo aprovado/);});
''';f.write_text(s,encoding='utf-8')
