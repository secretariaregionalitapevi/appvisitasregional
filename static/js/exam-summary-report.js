(() => {
  'use strict';
  const fields=['musicos_culto_oficial','musicos_oficializacao','musicos_troca_instrumento','organistas_rjm','organistas_culto_oficial','organistas_oficializacao','organistas_testes_especiais'];
  function build({groups=[],totals={},municipality='Toda a Regional',actor='Usuário',now=new Date()}){
    const navy='#1e4b7a',blue='#35658e',pale='#eaf2f8';
    const head=(text,extra={})=>({text,color:'#fff',fillColor:navy,bold:true,alignment:'center',fontSize:8,...extra});
    const body=[
      [head('REGIÃO',{rowSpan:2,alignment:'left',margin:[0,12,0,0]}),head('MÚSICOS',{colSpan:3}),{}, {},head('ORGANISTAS',{colSpan:4,fillColor:blue}),{}, {}, {},head('TOTAL\nGERAL',{rowSpan:2,margin:[0,7,0,0]})],
      [{},...['Culto Oficial','Oficialização','Troca de\ninstrumento','RJM','Culto Oficial','Oficialização','Emergência'].map((text,index)=>head(text,{fillColor:index<3?navy:blue})),{}]
    ];
    const dataRow=(item,total=false)=>[
      {text:total?'TOTAIS GERAIS':String(item.grupo||''),bold:true,color:navy,alignment:'left'},
      ...fields.map(field=>({text:Number(item[field]||0),alignment:'center',bold:total,color:total?navy:'#263746'})),
      {text:Number(item.total||0),alignment:'center',bold:true,color:navy,fillColor:pale,fontSize:11}
    ];
    body.push(...groups.map(item=>dataRow(item)),dataRow(totals,true));
    return {
      pageSize:'A4',pageOrientation:'landscape',pageMargins:[28,100,28,34],
      header:(page,pages)=>({margin:[28,16,28,0],columns:[{width:190,text:''},{width:'*',stack:[
        {text:'CONGREGAÇÃO CRISTÃ NO BRASIL',fontSize:15,bold:true,alignment:'center'},
        {text:'Regional Itapevi - São Paulo',fontSize:9,alignment:'center',margin:[0,2,0,0]},
        {text:'MÚSICA',fontSize:12,bold:true,color:navy,alignment:'center',margin:[0,5,0,2]},
        {text:'Relatório de Exames e Testes',fontSize:9,alignment:'center'}]},
        {width:190,fontSize:7,alignment:'right',stack:[{text:`Página ${page} de ${pages}`,bold:true},
          {text:[{text:'Emissão: ',bold:true},`${now.toLocaleDateString('pt-BR')} ${now.toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit'})}`]},
          {text:[{text:'Município: ',bold:true},municipality],noWrap:true},
          {text:[{text:'Responsável: ',bold:true},'Secretaria Regional da Música']}]}]}),
      footer:(page,pages)=>({margin:[28,5,28,0],fontSize:7,color:'#526371',columns:[
        {text:'Música · Exames e Testes'},
        {text:[{text:'Impresso por: ',bold:true},`${actor} - Página ${page} de ${pages}`],alignment:'right'}]}),
      content:[
        {text:'CONTROLE PELOS QUATRO AGRUPAMENTOS MUNICIPAIS',bold:true,color:navy,fontSize:10,margin:[0,0,0,8]},
        {table:{widths:['*'],body:[[{text:[{text:'LEITURA EXECUTIVA  ',bold:true},
          `${Number(totals.total||0)} exames · ${Number(totals.musicos_total||0)} de músicos · ${Number(totals.organistas_total||0)} de organistas`],
          fillColor:pale,color:navy,margin:[8,7,8,7]}]]},layout:'noBorders',margin:[0,0,0,12]},
        {table:{headerRows:2,dontBreakRows:true,widths:[155,...Array(7).fill('*'),58],body},layout:{
          fillColor:row=>row===body.length-1?pale:row>=2?(row%2?'#f4f6f8':'#fff'):null,
          hLineColor:()=>'#c8d1da',vLineColor:()=>'#d8dee5',hLineWidth:()=>.5,vLineWidth:()=>.4,
          paddingLeft:()=>6,paddingRight:()=>6,paddingTop:row=>row<2?7:10,paddingBottom:row=>row<2?7:10}}
      ],defaultStyle:{font:'Roboto',fontSize:9}
    };
  }
  window.ExamSummaryReport={build};
})();
