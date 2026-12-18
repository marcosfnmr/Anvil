const devices={
 'SCADA-01':['Supervisión','screen','10.20.0.10','SCADA','Supervisor'],
 'HMI-01':['Panel de operador','screen','10.20.0.11','HMI','Operación'],
 'SW-01':['Switch industrial','net','10.20.0.1','Ethernet','Distribución'],
 'PLC-01':['Control de bombeo','cpu','10.20.0.20','PLC S7','Controlador'],
 'IO-01':['E/S remotas','device','10.20.0.21','Modbus TCP','Adquisición'],
 'TK-101':['Agua bruta','tank','74,2 %','Nivel','742 L'],
 'TK-102':['Agua tratada','tank','58,6 %','Nivel','586 L'],
 'P-101':['Bomba principal','pump','42,6 m³/h','Caudal','1.450 rpm'],
 'P-102':['Bomba de reserva','pump','0,0 m³/h','Caudal','0 rpm'],
 'PT-101':['Presión de línea','pulse','2,80 bar','Presión','2,50 – 3,50 bar']
};
const ids=Object.keys(devices), variants=['Ingeniería clásica','Operación moderna','Ingeniería avanzada'];
const btn=(action,icon,label='',cls='',title='')=>'<button type="button" class="'+cls+'" data-act="'+action+'" '+(title?'aria-label="'+title+'" title="'+title+'"':'')+'>'+(icon?ico(icon):'')+label+'</button>';
const pick=(id,label,cls='')=>'<button type="button" class="'+cls+(state.id===id?' chosen':'')+'" data-id="'+id+'">'+label+'</button>';
const tab=(key,values)=>'<div class="tabs">'+values.map((v,i)=>btn(key+':'+i,'',v,state[key]===i?'active':'')).join('')+'</div>';
const status=()=>'<span class="live '+(state.pause?'paused':'')+'"><i></i>'+(state.pause?'En pausa':'En marcha')+'</span>';
const play=()=>btn('pause',state.pause?'play':'pause',state.pause?'Reanudar':'Pausar','run');
const clock=()=>'<span class="clock">'+ico('clock',15)+'<time>00:18:42</time></span>';
const tools=()=>'<div class="zoom">'+btn('out','minus','','','Alejar')+'<span>'+state.zoom+' %</span>'+btn('in','plus','','','Acercar')+btn('fit','fit','','','Ajustar vista')+'</div>';
const switcher=()=>'<details class="switch"><summary>Propuesta '+variant+' '+ico('down',14)+'</summary><div>'+variants.map((v,i)=>'<a href="?v='+ 'ABC'[i]+'">'+'ABC'[i]+' · '+v+'</a>').join('')+'<a href="./">Comparar las tres</a></div></details>';
const rows=arr=>arr.map(([k,v])=>'<div class="pair"><span>'+k+'</span><b>'+v+'</b></div>').join('');
const tree=(list,subtitle=false)=>list.map(id=>pick(id,ico(devices[id][1])+'<span>'+id+(subtitle?'<small>'+devices[id][0]+'</small>':'')+'</span><i class="led '+(id==='P-102'?'idle':'')+'"></i>','tree-item')).join('');
const points=[['TK-101','Nivel de agua bruta','74,2 %'],['P-101','Caudal de impulsión','42,6 m³/h'],['PT-101','Presión de línea','2,80 bar'],['TK-102','Nivel de agua tratada','58,6 %']];
function records(which){
 const log=[['10:18:42','PT-101','Presión estabilizada en 2,80 bar','Información'],['10:17:25','TK-101','Nivel superior al umbral de aviso del 70 %',state.ack?'Reconocido':'Aviso'],['10:16:08','P-101','Bomba principal en marcha','Operación'],['10:15:12','PLC-01','Comunicación establecida','Sistema']];
 const headers=which===1?['Etiqueta','Variable','Lectura','Calidad']:['Hora','Origen','Descripción','Tipo'];
 const data=which===1?points.map(p=>[...p,'Buena']):which===2?[log[1]]:log;
 return '<div class="table-wrap"><table><thead><tr>'+headers.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+data.map(r=>'<tr>'+r.map((v,i)=>'<td>'+(devices[v]?pick(v,v,'link'):i===3?'<span class="'+(v==='Aviso'?'warn':'')+'">'+v+'</span>':v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
const graphic=(s)=>'<div class="viewport"><div class="drawing" style="transform:scale('+state.zoom/100+')">'+s+'</div></div>';
function info(id){
 const [name,icon,value,type,extra]=devices[id],physical=ids.indexOf(id)>=5;
 return '<div class="asset-title"><span class="device-icon">'+ico(icon,24)+'</span><div><strong>'+id+'</strong><small>'+name+'</small></div></div>'+
 rows(physical?[[type,value],['Referencia',extra],['Control','PLC-01'],['Calidad','Buena']]:[['Tipo',type],['Función',extra],['Dirección IP',value],['Subred','255.255.255.0']]);
}
function aView(){
 const id=state.id;
 return '<header class="top">'+logo+'<span class="divider"></span><strong>Estación de bombeo</strong><small>/ Planta Norte</small><span class="push"></span>'+status()+switcher()+'</header>'+
 '<div class="bar">'+btn('search','search','Buscar equipo')+'<em></em>'+btn('validate','check','Validar proyecto')+'<em></em>'+play()+btn('step','next','Un ciclo')+clock()+'<span class="push"></span>'+tools()+'</div>'+
 '<div class="a-grid"><aside class="tree"><h3>Árbol del proyecto '+ico('tree')+'</h3><div class="treebody"><b>'+ico('down',14)+ico('folder')+'Planta Norte</b>'+
 ['Supervisión','Red de control','Campo'].map((name,i)=>'<details open><summary>'+ico('folder')+name+'</summary>'+tree([ids.slice(0,2),ids.slice(2,5),ids.slice(5)][i])+'</details>').join('')+'</div><div class="sidefoot">'+ico('device')+'10 equipos · 3 grupos</div></aside>'+
 '<main><div class="doc-tabs">'+['Vista de red','Proceso','Variables'].map((v,i)=>btn('view:'+i,['net','plant','list'][i],v,i===state.view?'active':'')).join('')+'</div>'+
 '<div class="crumb">'+ico('folder',15)+'Planta Norte '+ico('right',13)+' Estación de bombeo '+ico('right',13)+'<b>'+['Red de control','Proceso hidráulico','Tabla de variables'][state.view]+'</b></div>'+
 '<section class="canvas">'+(state.view===2?records(1):graphic(state.view===1?processView():network()))+'</section>'+
 '<div class="bottom">'+tab('data',['Diagnóstico','Variables','Avisos · '+(state.ack?'0':'1')])+records(state.data)+(state.data===2?ack():'')+'</div></main>'+
 '<aside class="properties"><h3>Inspector de equipo '+ico('settings')+'</h3>'+tab('prop',['Propiedades','Estado'])+'<div class="props">'+(state.prop?'<div class="asset-title">'+ico('pulse')+id+'</div>'+rows([['Comunicación','Conectado'],['Muestras','1.122'],['Latencia','4 ms'],['Calidad','Buena']]):info(id))+
 '<h4>Parámetros de operación</h4>'+rows([['Ciclo','100 ms'],['Modo','Automático'],['Zona','Control · L1']])+'<h4>Señales asociadas</h4>'+points.slice(0,3).map(p=>pick(p[0],ico('pulse',14)+p[0]+'<b>'+p[2]+'</b>','signal')).join('')+'</div></aside></div>'+
 '<footer>'+ico('check',14)+'Proyecto en línea <em></em> '+id+'<span class="push"></span> Simulación local <em></em> Ciclo 100 ms <em></em> '+(state.ack?'Sin avisos pendientes':'1 aviso pendiente')+'</footer>';
}
function ack(){return state.ack?'<span class="ok">'+ico('check')+'Reconocido</span>':btn('ack','check','Reconocer','ack')}
function chart(c=false){
 const w=c?810:360,h=c?112:145;
 return '<div class="plot">'+svg(w+54,h+36,many(5,i=>path('M32 '+(9+i*h/4)+'h'+w,c?'#30404c':'#dce6e8',1)+txt(23,13+i*h/4,c||state.series===2?100-i*25:state.series===1?60-i*15:4-i*.5,11,c?'#aabcca':'#637580',500,'end'))+
 group(32,9,trend(w,h,c?3:state.series,true,64+state.range*46)+(c?trend(w,h,4,false,64+state.range*46):''))+
 many(5,i=>txt(34+i*(w-6)/4,h+29,i===4?'Ahora':'−'+([15,60,240][state.range]*(4-i)/4).toFixed(0)+' min',11,c?'#aabcca':'#60747c',500,i===0?'start':i===4?'end':'middle')),'chart')+'</div>';
}
const range=()=>tab('range',['15 min','1 h','4 h']);
const warning=()=>'<div class="notice '+(state.ack?'done':'')+'">'+ico(state.ack?'check':'alert',21)+'<div><b>TK-101 · Nivel alto</b><small>10:17:25 · 74,2 % sobre el umbral del 70 %</small></div>'+ack()+'</div>';
const navNames=['Proceso','Tendencias','Equipos','Eventos'];
function bView(){
 return '<header class="top">'+logo+'<span class="divider"></span><b>Planta Norte</b><span class="push"></span>'+clock()+btn('view:3','bell',state.ack?'':'1','alerts','Ver avisos')+switcher()+'</header>'+
 '<div class="b-grid"><aside class="rail">'+navNames.map((x,i)=>btn('view:'+i,['grid','trend','device','list'][i],x,state.view===i?'active':'')).join('')+'</aside>'+
 '<main><div class="pagehead"><div><p>PLANTA NORTE &nbsp; / &nbsp; LÍNEA 01</p><h1>Estación de bombeo</h1></div><span class="push"></span>'+status()+play()+'</div>'+
 '<div class="metrics">'+points.map(([id,n,v],i)=>pick(id,'<span>'+ico(['drop','pulse','settings','tank'][i])+n+'</span><strong>'+v.split(' ')[0]+' <small>'+v.split(' ')[1]+'</small></strong>'+svg(108,40,trend(108,40,[0,1,0,1][i],true,36),'spark'),'metric')).join('')+'</div>'+
 '<div class="b-work"><section class="sheet flow"><div class="sheet-head"><h2>'+['Vista de proceso','Histórico de señales','Equipos de planta','Registro de eventos'][state.view]+'</h2><span class="push"></span>'+(state.view===0?tools():state.view===1?range():'')+'</div>'+
 [graphic(processView()),'<div class="widechart">'+tab('series',['Presión (bar)','Caudal (m³/h)','Nivel (%)'])+chart()+'</div>','<div class="equipment">'+tree(ids,true)+'</div>',records(0)][state.view]+
 (state.view===0?'<div class="legend"><span>Flujo activo</span><span>En espera</span><span class="push"></span>Selecciona un equipo para inspeccionarlo</div>':'')+'</section>'+
 '<aside class="sheet readout"><div class="sheet-head"><h2>Detalle de equipo</h2>'+btn('search','search','','','Buscar equipo')+'</div>'+info(state.id)+'<div class="sheet-head history"><h2>Tendencia</h2>'+range()+'</div>'+chart()+'</aside></div>'+
 '<section class="sheet alert-sheet"><div class="sheet-head"><h2>Avisos de planta</h2>'+btn('view:3','list','Ver eventos')+'</div>'+warning()+'</section></main></div>';
}
function cView(){
 const id=state.id;
 return '<header class="top">'+logo+'<span class="divider"></span>'+ico('folder')+'Planta Norte '+ico('right',14)+'<b>Estación de bombeo</b><span class="push"></span>'+btn('search','search','Buscar','find')+switcher()+'</header>'+
 '<div class="c-grid"><aside class="c-tree"><div class="sheet-head"><h2>Explorador</h2>'+ico('layers')+'</div><p>PROCESO &nbsp; 05</p>'+tree(ids.slice(5),true)+'<p>CONTROL &nbsp; 05</p>'+tree(ids.slice(0,5))+'</aside>'+
 '<main class="'+(state.view?'light':'')+'"><div class="c-tools">'+tab('view',['Planta','Esquema','Red'])+'<span class="push"></span>'+tools()+'</div>'+
 '<div class="canvas">'+graphic([iso(),processView(),network()][state.view])+'<div class="coordinates">'+ico('box',16)+['Isométrica · Vista general','Proceso · Vista frontal','Topología · Vista lógica'][state.view]+'</div></div>'+
 '<section class="traces"><div class="sheet-head">'+tab('data',['Tendencias','Eventos','Señales'])+'<span class="push"></span>'+(state.data===0?range():'')+'</div>'+
 (state.data===0?'<div class="keys"><span>TK-101 &nbsp; 74,2 %</span><span>TK-102 &nbsp; 58,6 %</span></div>'+chart(true):records(state.data===1?0:1))+'</section></main>'+
 '<aside class="c-inspect"><div class="sheet-head"><h2>Inspector</h2>'+ico('settings')+'</div>'+info(id)+'<div class="subblock"><p>SIMULACIÓN</p><div class="time-row">'+clock()+status()+'</div><div class="sim-buttons">'+play()+btn('step','next','Un ciclo')+'</div>'+tab('speed',['0,5×','1×','2×','5×'])+'</div><div class="subblock"><p>AVISOS &nbsp; '+(state.ack?'00':'01')+'</p>'+warning()+'</div></aside></div>'+
 '<footer>'+ico('pulse',16)+' Motor de simulación <em></em> Ciclo 100 ms <span class="push"></span> Datos de ejemplo <em></em> 10 equipos</footer>';
}
