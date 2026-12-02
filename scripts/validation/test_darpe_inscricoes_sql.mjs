// Banco PostgreSQL isolado em memória; nenhuma conexão com produção.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {PGlite} from '../../tmp/ministry-sql/node_modules/@electric-sql/pglite/dist/index.js';
const db = new PGlite();
await db.exec('create role anon; create role authenticated; create role service_role bypassrls;');
const sql = await fs.readFile('scripts/migrations/067_darpe_inscricoes_publicas.sql', 'utf8');
await db.exec(sql);
await db.exec(sql);
const first = '00000000-0000-0000-0000-000000000001';
const second = '00000000-0000-0000-0000-000000000002';
const insert = id => db.query(`insert into darpe_inscricoes(id,nome_completo,cpf,cidade,comum,dados)
  values($1,'Pessoa teste','52998224725','ITAPEVI','BR-21-0001','{}')`, [id]);
await db.exec('set role service_role');
await insert(first);
await assert.rejects(() => insert(second), /duplicate key/);
await assert.rejects(() => db.query('update darpe_inscricoes set nome_completo=$1 where id=$2', ['Outro nome', first]), /imutáveis/);
await assert.rejects(() => db.query("update darpe_inscricoes set status='RECEBIDA' where id=$1", [first]), /check constraint/);
await assert.rejects(() => db.query("update darpe_inscricoes set status='DEVOLVIDA',reviewed_at=now(),reviewed_by='operador' where id=$1", [first]), /check constraint/);
await db.query("update darpe_inscricoes set status='DEVOLVIDA',observacao='Corrigir dados',reviewed_at=now(),reviewed_by='operador',reviewed_by_name='Operador DARPE' where id=$1 and status='PENDENTE'", [first]);
await assert.rejects(() => db.query("update darpe_inscricoes set status='RECEBIDA' where id=$1", [first]), /já foi conferida/);
await insert(second); // A devolução permite uma ficha corrigida sem apagar o histórico.
const concurrent = await db.query("update darpe_inscricoes set status='RECEBIDA',reviewed_at=now(),reviewed_by='outro' where id=$1 and status='PENDENTE' returning id", [first]);
assert.equal(concurrent.rows.length, 0);
for (const role of ['anon', 'authenticated']) {
  await db.exec(`reset role; set role ${role}`);
  await assert.rejects(() => db.query('select * from darpe_inscricoes'), /permission denied/);
  await assert.rejects(() => insert('00000000-0000-0000-0000-000000000003'), /permission denied/);
}
await db.close();
console.log('DARPE SQL: reaplicação, duplicidade, imutabilidade, autoria, devolução, concorrência e RLS validados.');
