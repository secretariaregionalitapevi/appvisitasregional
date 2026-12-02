'use strict';
const crypto = require('node:crypto');
const BASE = '/ficha_darpe';
const CITIES = ['CAUCAIA DO ALTO','COTIA','ITAPEVI','JANDIRA','PIRAPORA DO BOM JESUS','SANTANA DE PARNAIBA','VARGEM GRANDE PAULISTA'];
const ROLES = {musico:'Músico',organista:'Organista',encarregado:'Encarregado'};
const FUNCTIONS = {darpe_ministerio:'Ministério',darpe_atendente:'Atendente',darpe_colaborador:'Colaborador',darpe_encarregado:'Encarregado',darpe_musico:'Músico',darpe_organista:'Organista'};
const CONSENT = 'Autorizo a Congregação Cristã no Brasil – CCB a tratar meus dados pessoais, inclusive sensíveis, para a gestão da Música, os quais não serão divulgados a terceiros.';
const DECLARATION = 'DECLARO ser de minha livre e espontânea vontade o propósito de colaborar na realização de evangelização promovida pela Congregação Cristã no Brasil em estabelecimentos atendidos pelo DARPE. DECLARO ainda estar ciente dos riscos inerentes ao exercício destas atividades, não havendo objeção por parte dos meus familiares.';
const FIELDS = [
 ['nome_completo','Nome completo (sem abreviações)','text',true,'identificacao'],
 ['nivel_sam','Nível registrado no SAM','text',true,'identificacao'],
 ['instrumento_oficializado','Instrumento e tonalidade registrados no SAM','text',true,'identificacao'],
 ['cpf','CPF','text',true,'identificacao'], ['rg','RG','text',true,'identificacao'],
 ['data_nascimento','Data de nascimento','date',true,'identificacao'],
 ['sexo','Sexo','select',true,'identificacao',['Masculino','Feminino']],
 ['estado_civil','Estado civil','select',true,'identificacao',['Solteiro(a)','Casado(a)','Viúvo(a)','Divorciado(a)','Separado(a)']],
 ['data_batismo','Data de batismo','date',true,'identificacao'],
 ['logradouro','Logradouro','text',true,'endereco'], ['numero','Número','text',true,'endereco'],
 ['complemento','Complemento','text',false,'endereco'], ['bairro','Bairro','text',true,'endereco'],
 ['cidade_endereco','Cidade do endereço','text',true,'endereco'], ['uf','Estado (UF)','select',true,'endereco',['AC','AL','AP','AM','BA','CE','DF','ES','GO','MA','MT','MS','MG','PA','PB','PR','PE','PI','RJ','RN','RS','RO','RR','SC','SP','SE','TO']],
 ['cep','CEP','text',true,'endereco'], ['ddd','DDD','text',true,'endereco'], ['telefone','Telefone','tel',true,'endereco'],
 ['whatsapp_secretario','WhatsApp do Secretário do DARPE responsável pelas assinaturas','tel',true,'endereco'],
 ['declaracao_local','Local da declaração','text',true,'assinaturas'], ['declaracao_data','Data da declaração','date',true,'assinaturas'],
 ['anciao','Nome do Ancião','text',true,'assinaturas'], ['cooperador','Nome do Cooperador Oficial','text',true,'assinaturas'],
 ['encarregado_regional','Nome do Encarregado Regional','text',true,'assinaturas'], ['encarregado_local','Nome do Encarregado Local','text',true,'assinaturas']
].map(([name,label,type,required,group,choices])=>({name,label,type,required,group,...(choices?{choices}:{})}));
const norm = value => String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim().replace(/\s+/g,' ').toUpperCase();
const code = value => String(value||'').match(/BR-\d{2}-\d{4}/i)?.[0]?.toUpperCase() || norm(value);
const city = value => CITIES.find(item=>norm(item)===norm(value));
const uuid = value => typeof value==='string'&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(value);
const fail = (message,status=400) => {throw Object.assign(Error(message),{status});};
function localDay(now=new Date()) {const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'America/Sao_Paulo',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(now).map(p=>[p.type,p.value]));return `${parts.year}-${parts.month}-${parts.day}`;}
function validDate(value,now=new Date()) {if(!/^\d{4}-\d{2}-\d{2}$/.test(value))return false;const d=new Date(value+'T12:00:00Z');return Number.isFinite(d.getTime())&&d.toISOString().slice(0,10)===value&&value>='1900-01-01'&&value<=localDay(now);}
function validCpf(value) {return /^\d{11}$/.test(value)&&new Set(value).size>1&&[9,10].every(n=>Number(value[n])===(Array.from(value.slice(0,n)).reduce((s,v,i)=>s+Number(v)*(n+1-i),0)*10%11)%10);}
function validate(raw,commons,now=new Date()) {
 if(!raw||typeof raw!=='object'||Array.isArray(raw))fail('Informe os dados da ficha.');
 if(typeof raw.cidade!=='string'||typeof raw.comum_congregacao!=='string')fail('Selecione uma comum da Regional Itapevi no catálogo.');
 const selected=commons.find(row=>row.comum===raw.comum_congregacao&&city(row.municipio)===city(raw.cidade));
 if(!selected||!city(raw.cidade))fail('Selecione uma comum da Regional Itapevi no catálogo.');
 if(typeof raw.funcao!=='string'||!Object.hasOwn(ROLES,raw.funcao))fail('Selecione Músico, Organista ou Encarregado.');
 const data={};
 for(const field of FIELDS){const v=raw[field.name]??'';if(typeof v!=='string'||v.length>180||/[\u0000-\u001f]/.test(v))fail(`${field.label}: valor inválido ou muito longo.`);const value=v.trim();if(field.required&&!value)fail(`Informe ${field.label.toLowerCase()}.`);if(value&&field.type==='date'&&!validDate(value,now))fail(`${field.label}: confira a data informada.`);if(field.choices&&!field.choices.includes(value))fail(`${field.label}: selecione uma opção válida.`);data[field.name]=value;}
 if(data.nome_completo.split(/\s+/).length<2)fail('Informe o nome completo, sem abreviações.');
 for(const [key,sizes] of [['cpf',[11]],['cep',[8]],['ddd',[2]],['telefone',[8,9]],['whatsapp_secretario',[10,11]]]){data[key]=data[key].replace(/\D/g,'');if(!sizes.includes(data[key].length))fail(`${FIELDS.find(f=>f.name===key).label}: confira os dígitos.`);}
 if(!validCpf(data.cpf))fail('CPF: confira os dígitos informados.');
 if(data.data_batismo<data.data_nascimento)fail('A data de batismo não pode ser anterior ao nascimento.');
 if(raw.consentimento!==true||raw.voluntariado!==true)fail('Confirme a autorização de dados e a declaração de voluntariado.');
 for(const key of Object.keys(FUNCTIONS)){if(raw[key]!==undefined&&typeof raw[key]!=='boolean')fail('Selecione funções válidas.');data[key]=raw[key]===true||key==='darpe_'+raw.funcao;}
 if(data.darpe_musico&&data.darpe_organista)fail('Selecione Músico ou Organista, nunca as duas funções.');
 if(raw.pessoa_id&&!uuid(raw.pessoa_id))fail('Selecione uma pessoa válida no SAM ou preencha os dados manualmente.');
 return {...data,instrumento_oficializado:data.instrumento_oficializado.toUpperCase(),funcao:raw.funcao,comum_congregacao:selected.comum,cidade:city(selected.municipio),consentimento:CONSENT,voluntariado:DECLARATION,pessoa_id:raw.pessoa_id||null,sam_origem:raw.pessoa_id?'SAM':'DECLARADO'};
}
function personView(row,type,common) {
 if(code(row.comum_congregacao)!==code(common)||['INATIVO','FALECIDO','EXCLUIDO'].includes(norm(row.status)))return null;
 const instrument=row.instrumento||'',organ=norm(instrument).includes('ORGAO');
 if(type==='organista'&&!organ||type==='musico'&&organ||type==='encarregado'&&!norm(row.cargo_ministerio).includes('ENCARREGAD'))return null;
 return {id:row.id,nome:String(row.nome_aluno||'').trim(),instrumento:instrument,tonalidade:row.tonalidade||'',nivel:row.nivel||'',cargo:row.cargo_ministerio||''};
}
const fingerprint = data => crypto.createHash('sha256').update(JSON.stringify(data)).digest('hex');
module.exports={BASE,CITIES,ROLES,FUNCTIONS,CONSENT,DECLARATION,FIELDS,norm,code,city,uuid,fail,localDay,validDate,validCpf,validate,personView,fingerprint};
