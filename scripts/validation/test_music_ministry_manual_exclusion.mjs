import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {PGlite} from '../../tmp/ministry-sql/node_modules/@electric-sql/pglite/dist/index.js';
const db=new PGlite();
await db.exec("create role anon;create role authenticated;create role service_role bypassrls;create table musica_eventos(id uuid primary key);create table musica_evento_presencas(id uuid primary key,evento_id uuid,situacao text);");
await db.exec(await fs.readFile('scripts/migrations/036_musica_ministerio_acompanhamento.sql','utf8'));
await db.exec(await fs.readFile('scripts/migrations/070_musica_ministerio_exclusao_presencas.sql','utf8'));
await db.exec(await fs.readFile('scripts/migrations/071_musica_ministerio_exclusao_manual.sql','utf8'));
await db.exec(await fs.readFile('scripts/migrations/072_musica_ministerio_exclusao_conferencias.sql','utf8'));
const event='00000000-0000-0000-0000-000000000001';
await db.query('insert into musica_eventos values($1)',[event]);
const remove=(key)=>db.query("select musica_ministerio_excluir_presencas($1,'LEGADO',$2,$3,$4) result",[event,[{person_key:key,source_record_ids:[]}],'operator','Operator']);
const states=['PRESENTE','JUSTIFICOU','SEM_REGISTRO','CONFERIR','SEM_DADOS','NAO_APLICA'];
for(const state of states){
 const person={person_key:'sam:'+state,nome:'Pessoa teste',comum:'BR-22-1',municipio:'ITAPEVI',roles:['ENCARREGADO_LOCAL'],situacao:state,observacoes:'Manual review'};
 await db.query('select musica_ministerio_conferir_legado($1,$2,0,$3,$4)',[event,person,'operator','Operator']);
 assert.equal((await remove(person.person_key)).rows[0].result.excluded,1);
 assert.equal((await remove(person.person_key)).rows[0].result.excluded,0);
 assert.equal((await db.query('select situacao from musica_ministerio_legado_conferencias where person_key=$1',[person.person_key])).rows[0].situacao,state);
}
assert.equal((await db.query("select count(*)::int n from musica_ministerio_auditoria where operacao='EXCLUIR_PRESENCA'")).rows[0].n,states.length);
await assert.rejects(()=>remove('sam:missing'),/Saved participation not found/);
await db.exec('set role anon');
await assert.rejects(()=>remove('sam:JUSTIFICOU'),/permission denied/);
await db.close();
console.log('PASS: manual exclusion, audit, idempotency, source preservation, invalid person and permissions');
