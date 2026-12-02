'use strict';
const fs=require('node:fs'),path=require('node:path');
const {PDFDocument,StandardFonts,rgb}=require('pdf-lib');
const ASSETS=path.join(__dirname,'../assets/darpe');
function dateBR(value){return /^\d{4}-\d{2}-\d{2}$/.test(String(value))?value.split('-').reverse().join('/'):'';}
function stamp(value){return new Intl.DateTimeFormat('pt-BR',{timeZone:'America/Sao_Paulo',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date(value)).replace(',','');}
function filename(record){return `Ficha_DARPE_${record.dados.funcao}_${stamp(record.created_at).replace(/[/: ]/g,'_')}.pdf`;}
function values(data){const months=['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro'];const [year,month,day]=String(data.declaracao_data||'').split('-');return {...data,ddd_formatted:'('+String(data.ddd||'')+')',cpf:String(data.cpf||'').replace(/\D/g,'').replace(/(\d{3})(\d{3})(\d{3})(\d{2})/,'$1.$2.$3-$4'),cep:String(data.cep||'').replace(/\D/g,'').replace(/(\d{5})(\d{3})/,'$1-$2'),data_nascimento:dateBR(data.data_nascimento),data_batismo:dateBR(data.data_batismo),date_day:day||'',date_month:months[Number(month)-1]||'',date_year:year||''};}
async function makePdf(record){
 const pdf=await PDFDocument.load(fs.readFileSync(path.join(ASSETS,'modelo.pdf')));const font=await pdf.embedFont(StandardFonts.Helvetica);const fields=JSON.parse(fs.readFileSync(path.join(ASSETS,'fields.json'),'utf8'));const data=values(record.dados);
 for(const field of fields){const page=pdf.getPage(field.page||0);if(field.clear){const [x,top,width,height]=field.clear;page.drawRectangle({x,y:page.getHeight()-top-height,width,height,color:rgb(1,1,1)});}if(field.box){const [x,top,width,height]=field.box;page.drawRectangle({x,y:page.getHeight()-top-height,width,height,borderColor:rgb(0,0,0),borderWidth:.45});}const text=field.checkbox?(data[field.key]?'X':''):String(data[field.key]??'').replace(/[\r\n\t]+/g,' ');if(!text)continue;let size=field.size||9;const measure=font.widthOfTextAtSize(text,size);if(measure>field.width)size=Math.max(5.5,size*field.width/measure);if(font.widthOfTextAtSize(text,size)>field.width)throw Error('O campo '+field.key+' excede o espaço do modelo aprovado. Revise o preenchimento.');page.drawText(text,{x:field.x,y:page.getHeight()-field.top-size,font,size,color:rgb(0,0,0)});}
 pdf.setTitle('Pedido de inscrição no D.A.R.P.E');pdf.setSubject('Modelo aprovado FICHA_INSCRICAO_DARPE');return Buffer.from(await pdf.save());
}
module.exports={makePdf,dateBR,stamp,filename};
